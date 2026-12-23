#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Threshold Manager
The injection threshold is fixed: no setting changes it
"""

from config import INJECTION_THRESHOLD_DEFAULT_S


class ThresholdManager:
    """Holds the injection threshold"""

    def __init__(self, shared_state=None):
        self.shared_state = shared_state
        self.injection_threshold = INJECTION_THRESHOLD_DEFAULT_S

    def refresh(self) -> float:
        return self.injection_threshold
