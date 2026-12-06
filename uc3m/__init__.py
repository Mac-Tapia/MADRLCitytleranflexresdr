"""
UC3M: the application layer of the MADRL thesis on CityLearn v3.

The Dec-POMDP (simulator, observations, actions, reward, CTDE state, KPI) lives in the CityLearn v3 layer of the
fork (CityLearn/citylearn/v3 and citylearn/dec_pomdp.py; every environment comes from make_citylearn_v3_simulator,
SPEC-016 D-V6-115). This package holds what is specific to the project around it: the campaign CLI, dataset
construction and splits, the training and evaluation pipeline of HAPPO, MATD3 and MAAC, statistics and reports.

The earlier facades of this package (UC3MEnv with the BACT context, the 7-axis reward and HPHI, AlgorithmFactory and
KPIEvaluator) duplicated the v3 layer, served the retired inherited package dataset and were on no training path; they were
removed on 2026-12-06 by the owner's decision and stay in the Git history.
"""

from __future__ import annotations

__version__ = "1.0.0"
__author__  = "UC3M Framework — MADRL Iquitos"
__license__ = "Apache 2.0"

__all__: list = []
