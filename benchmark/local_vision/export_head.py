"""Export the public-data ConvNeXt pilot head as plain float arrays for HA."""
import argparse
from pathlib import Path

import numpy as np
import torch

from .dataset import CLASSES
from .train import classifier


def export(source: Path, target: Path):
    assert CLASSES[2] == "spaghetti"
    head = classifier(768)
    head.load_state_dict(torch.load(source, map_location="cpu", weights_only=True))
    np.savez(target, **{k: t.numpy() for k, t in head.state_dict().items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    export(args.source, args.target)
