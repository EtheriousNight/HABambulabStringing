"""Exploratory binary head with equal class mass and balanced P1S/public weights."""

from collections import Counter


def balanced_weights(labels, private):
    counts = Counter(zip(labels, private, strict=True))
    domains = Counter(label for label, _ in counts)
    return [1 / (len(domains) * domains[label] * counts[label, local])
            for label, local in zip(labels, private, strict=True)]


def fit_binary(x, labels, private):
    import torch
    from torch import nn

    targets = [int(label == "spaghetti") for label in labels]
    weight = torch.tensor(balanced_weights(targets, private))
    y = torch.tensor(targets, dtype=x.dtype)
    head = nn.Linear(x.shape[1], 1)
    nn.init.zeros_(head.weight)
    nn.init.zeros_(head.bias)
    optimizer = torch.optim.LBFGS(head.parameters(), max_iter=100, line_search_fn="strong_wolfe")

    def closure():
        optimizer.zero_grad()
        loss = nn.functional.binary_cross_entropy_with_logits(
            head(x).flatten(), y, weight=weight, reduction="sum"
        ) + 0.0005 * head.weight.square().sum()
        loss.backward()
        return loss

    optimizer.step(closure)
    return head.eval()
