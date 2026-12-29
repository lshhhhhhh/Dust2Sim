"""Fit marginal Gaussian scales from the training split's pre-spread residuals.

Input CSV columns are group,range,x,z. Group indices follow aim_ray.pyx.
Range is horizontal distance in Source units. x and z are signed errors
standardized by the existing conditional regressions. Never include held-out
shots, spread, hit groups, damage or kill outcomes in this export.
"""
import argparse
import ast
import csv
import json
import math
from pathlib import Path
from statistics import NormalDist, fmean, median


QUARTILE = NormalDist().inv_cdf(.75)


def mad_sigma(values):
    center = median(values)
    return median(abs(v - center) for v in values) / QUARTILE


def calibrate(groups, rows):
    buckets = [[] for _ in groups]
    for row in rows:
        index = int(row["group"])
        distance, x, z = (float(row[k]) for k in ("range", "x", "z"))
        if not 0 <= index < len(groups) or not all(map(math.isfinite, (distance, x, z))):
            raise ValueError("Invalid aim residual")
        if distance >= 80:
            buckets[index].append((x, z))

    result = []
    for index, (prior, pairs) in enumerate(zip(groups, buckets)):
        if len(pairs) != prior["n"] or len(pairs) < 2:
            raise ValueError(f"Training count mismatch in group {index}")
        x, z = zip(*pairs)
        if any(not math.isclose(fmean(v), m, abs_tol=1e-7)
               for v, m in zip((x, z), prior["mean"])):
            raise ValueError(f"Training mean mismatch in group {index}")
        xx, xz, zz = prior["cov"]
        if not (xx > 0 and xx*zz > xz*xz):
            raise ValueError(f"Invalid prior covariance in group {index}")
        rho = xz / (math.sqrt(xx) * math.sqrt(zz))
        sx, sz = mad_sigma(x), mad_sigma(z)
        if not (sx > 0 and sz > 0):
            raise ValueError(f"Degenerate residual scale in group {index}")
        result.append({**prior, "cov": [sx*sx, rho*(sx*sz), sz*sz]})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("residuals", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path,
                        default=Path(__file__).resolve().parents[1] / "cpp/aim_fit.pxi")
    args = parser.parse_args()
    header, rest = args.model.read_text("utf8").split('json.loads(b"".join([\n', 1)
    chunks, suffix = rest.split(']))\n', 1)
    model = json.loads(b"".join(ast.literal_eval("[" + chunks + "]")))
    with args.residuals.open(encoding="utf-8-sig", newline="") as src:
        model["gaussian"] = calibrate(model["gaussian"], csv.DictReader(src))
    data = json.dumps(model, separators=(",", ":"), allow_nan=False).encode()
    packed = ''.join(f'    {data[i:i+1536]!r},\n' for i in range(0, len(data), 1536))
    args.output.write_text(header + 'json.loads(b"".join([\n' + packed + ']))\n' + suffix,
                           encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
