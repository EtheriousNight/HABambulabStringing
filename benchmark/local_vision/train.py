"""Small CPU transfer-learning pilot, isolated from the Home Assistant package."""

from __future__ import annotations

import argparse
import json
from io import BytesIO
from pathlib import Path

import torch
from PIL import Image, ImageOps
from torch import nn
from torchvision import models, transforms

from .dataset import CLASSES, prepare

SEED = 1729
BACKBONES = ("efficientnet_b0", "convnext_tiny")


def features(name, samples):
    weights = models.get_model_weights(name).IMAGENET1K_V1
    model = models.get_model(name, weights=weights)
    model.classifier[-1] = nn.Identity()
    model.eval()
    normalize = weights.transforms()
    transform = transforms.Compose([
        transforms.Resize((224, 224), interpolation=normalize.interpolation),
        transforms.ToTensor(),
        transforms.Normalize(normalize.mean, normalize.std),
    ])

    def tensor(sample):
        with Image.open(BytesIO(sample.data)) as image:
            return transform(ImageOps.exif_transpose(image).convert("RGB"))

    chunks = []
    with torch.no_grad():
        for start in range(0, len(samples), 16):
            batch = torch.stack([tensor(s) for s in samples[start:start + 16]])
            chunks.append(model(batch))
    return torch.cat(chunks)


def classifier(feature_count):
    return nn.Sequential(
        nn.LayerNorm(feature_count), nn.Linear(feature_count, 128),
        nn.GELU(), nn.Dropout(0.3), nn.Linear(128, len(CLASSES)),
    )


def fit(x, labels):
    torch.manual_seed(SEED)
    head = classifier(x.shape[1])
    target = torch.tensor([CLASSES.index(label) for label in labels])
    loss = nn.CrossEntropyLoss(weight=1 / target.bincount().float())
    optimizer = torch.optim.AdamW(head.parameters(), lr=0.001)
    for _ in range(40):
        for indices in torch.randperm(len(x)).split(64):
            optimizer.zero_grad()
            loss(head(x[indices]), target[indices]).backward()
            optimizer.step()
    return head.eval()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(4)
    train, project, skz, stats = prepare(args.data)
    print(stats, flush=True)
    manifest = [
        {"split": split, "file": s.name, "label": s.label, "sha256": s.digest}
        for split, samples in (("train", train), ("project", project), ("skz", skz))
        for s in samples
    ]
    info = {"data": stats, "manifest": manifest, "predictions": {}}
    for name in BACKBONES:
        print(f"Trainiere {name} …", flush=True)
        x = features(name, train)
        head = fit(x, [s.label for s in train])
        torch.save(head.state_dict(), args.output / f"{name}.pt")
        evaluation = project + skz
        with torch.no_grad():
            probabilities = head(features(name, evaluation)).softmax(dim=1)
        info["predictions"][name] = {
            s.name: dict(zip(CLASSES, probs, strict=True))
            for s, probs in zip(evaluation, probabilities.tolist(), strict=True)
        }
        (args.output / "run.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    main()
