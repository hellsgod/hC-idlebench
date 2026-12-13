# SPDX-License-Identifier: GPL-3.0-only
"""Shared scoring policy. Dispersion affects the decision only."""
from statistics import median

DEFAULT_METHOD = 4
METHODS = (3, 4)


def tolerance(metric, reference, method):
    if method not in METHODS:
        raise ValueError('Unknown scoring method')
    if metric.endswith('_us'):
        wakeup = metric.startswith(('cyclic_', 'schbench_wakeup_'))
        floor = 2 if method == 4 and wakeup else 10
        return max(.05 * reference, floor)
    return max(.02 * reference, .02 if metric == 'ts_PkgWatt' else 0)


def paired_margin(gaps, method):
    """Use the unscaled median absolute deviation of paired score gaps."""
    if method == 3 or len(gaps) < 3:
        return 2
    center = median(gaps)
    return 2 + median(abs(x - center) for x in gaps)


def method_arg(parser):
    parser.add_argument('--method', type=int, choices=METHODS, default=DEFAULT_METHOD,
                        help='Scoring method (default 4, historical 3)')
