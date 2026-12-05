from __future__ import annotations

from .base_solver import BaseSolver
from .types import SolverCellHint, CoveredCheck
from ..constants import MineState, STATUS_SOLVED


class MineBotSolver(BaseSolver):
    _covered_check_tuple: tuple[CoveredCheck, ...]

    def _solve(self) -> tuple[str, list[SolverCellHint]] | None:
        self._covered_check_tuple = tuple(self._covered_map.values())

        self._deepseek()

        # 构造提示
        hints = []
        for item in self._covered_check_tuple:
            # 计算概率
            probability_list = item.calculate_probability_count()
            if not probability_list:
                continue
            hints.append(self._hint(item.row, item.column, probability_list))
        return STATUS_SOLVED, hints

    def _deepseek(self, deep: int = 0):
        if deep >= len(self._covered_check_tuple):
            for item in self._covered_check_tuple:
                item.solve_count[item.mine_state] += 1
            return
        covered_check = self._covered_check_tuple[deep]
        covered_check.is_checked = True
        for state in MineState:
            covered_check.mine_state = state
            if covered_check.check_valid():
                self._deepseek(deep + 1)
        covered_check.is_checked = False
        return
