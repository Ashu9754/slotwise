import math
import random
from collections import Counter, defaultdict
from itertools import pairwise

text = """the guest paid the deposit . the guest missed the visit .
the host marked the visit . the guest paid the balance ."""

following = defaultdict(Counter)
words = text.split()
for current, after in pairwise(words):
    following[current][after] += 1


def probabilities(word, temperature=1.0):
    counts = following[word]
    weights = {w: math.exp(math.log(c) / temperature) for w, c in counts.items()}
    total = sum(weights.values())
    return {w: round(v / total, 2) for w, v in weights.items()}


def write(start, length, rng):
    out = [start]
    for _ in range(length):
        options = probabilities(out[-1])
        out.append(rng.choices(list(options), list(options.values()))[0])
    return " ".join(out)


print(probabilities("the"))
print(probabilities("the", temperature=0.3))
print(write("the", 9, random.Random(4)))
print(write("the", 9, random.Random(11)))
