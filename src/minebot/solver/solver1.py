from __future__ import annotations

from .base_solver import BaseSolver
from .types import SolverCellHint, RevealedCheck, CoveredCheck, MINE_TABLE
from ..constants import STATUS_SOLVED


class MineBotSolver(BaseSolver):
    _revealed_check_tuple: tuple[RevealedCheck, ...]
    _covered_check_tuple: tuple[CoveredCheck, ...]

    def _solve(self) -> tuple[str, list[SolverCellHint]] | None:
        self._revealed_check_tuple = tuple(self._revealed_map.values())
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
        if deep >= len(self._revealed_check_tuple):
            for item in self._covered_check_tuple:
                item.solve_count[item.mine_state] += 1
            return
        revealed_check: RevealedCheck = self._revealed_check_tuple[deep]
        covered_list = revealed_check.covered
        # 获取已设值的盖格作为前缀
        prefix = tuple(item.mine_state for item in covered_list if item.is_checked)
        # 周围格子数量
        n = len(covered_list)
        # 当前提示数字的模长平方
        norm_square = revealed_check.norm_square
        # 获取需要修改部分
        uncheck = tuple(item for item in covered_list if not item.is_checked)
        for comb in MINE_TABLE.prefix_query(n, norm_square, prefix):
            for mine_state, item in zip(comb, uncheck, strict=True):
                item.mine_state = mine_state
                item.is_checked = True
            self._deepseek(deep + 1)
            for item in uncheck:
                item.is_checked = False
