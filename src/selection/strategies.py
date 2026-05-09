import random
from collections import defaultdict
from src.types import ScoredItem


def top_k(items: list[ScoredItem], k: int) -> list[ScoredItem]:
    """按 final_score 降序取 Top-K"""
    sorted_items = sorted(items, key=lambda x: x.final_score, reverse=True)
    return sorted_items[:k]


def threshold_filter(items: list[ScoredItem], threshold: float) -> list[ScoredItem]:
    """过滤 final_score > threshold 的项"""
    return [item for item in items if item.final_score >= threshold]


def stratified_sample(
    items: list[ScoredItem],
    ratio: dict[str, float],
    total: int,
    seed: int = 42,
) -> list[ScoredItem]:
    """按难度分层采样"""
    rng = random.Random(seed)
    buckets = defaultdict(list)
    for item in items:
        buckets[item.difficulty].append(item)

    # 每个桶内按分数排序
    for diff in buckets:
        buckets[diff].sort(key=lambda x: x.final_score, reverse=True)

    selected = []
    for difficulty, r in ratio.items():
        n = int(total * r)
        pool = buckets.get(difficulty, [])
        selected.extend(pool[:n])

    rng.shuffle(selected)
    return selected


def combine(
    items: list[ScoredItem],
    top_k_val: int,
    threshold: float,
    ratio: dict[str, float],
    total: int,
    seed: int = 42,
) -> list[ScoredItem]:
    """组合策略：先过滤，再分层采样"""
    filtered = threshold_filter(items, threshold)

    if len(filtered) <= total:
        result = top_k(items, total)
    else:
        result = stratified_sample(filtered, ratio, total, seed)

    return result
