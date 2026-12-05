from __future__ import annotations

from .base_solver import BaseSolver
from .types import SolverCellHint


class MineBotSolver(BaseSolver):
    def _solve(self) -> tuple[str, list[SolverCellHint]] | None:
        """复制本模块后，在这里编写算法。

        可直接使用棋盘矩阵、余雷计数和已建好的约束图。
        用 self._hint 构造单格提示，返回状态与提示列表。
        """
        return None
