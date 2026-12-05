from __future__ import annotations

from collections import Counter
from typing import TypeAlias

from .base_solver import BaseSolver
from .types import SolverCellHint, RevealedCheck, MINE_TABLE
from ..constants import MineState, STATUS_SOLVED

MineDP: TypeAlias = dict[tuple[int, int], Counter[MineState]]


class MineBotSolver(BaseSolver):

    def _solve(self) -> tuple[str, list[SolverCellHint]] | None:
        self._revealed_check_set = set(self._revealed_map.values())
        self._covered_check_tuple = tuple(self._covered_map.values())

        # 构建关联组
        revealed_group: list[list[RevealedCheck]] = []
        while self._revealed_check_set:
            tg: list[RevealedCheck] = []
            tr = next(iter(self._revealed_check_set), None)
            while tr:
                tg.append(tr)
                self._revealed_check_set.remove(tr)

                tr_set: set[RevealedCheck] = set()
                for c_item in tr.covered:
                    c_item.is_checked = True
                    for r_item in c_item.revealed:
                        if r_item in self._revealed_check_set:
                            tr_set.add(r_item)

                max_cover = 0
                tr = None
                for r_item in tr_set:
                    count = r_item.mark_count()
                    if count > max_cover:
                        max_cover = count
                        tr = r_item

            if tg:
                revealed_group.append(tg)
        # 重置
        for e in self._covered_check_tuple:
            e.is_checked = False

        for g in revealed_group:
            self.dp: tuple[dict[tuple[MineState, ...], MineDP]] = tuple(dict() for _ in range(len(g)))
            self._deepseek(g)

        # 构造提示
        hints = []
        for item in self._covered_check_tuple:
            # 计算概率
            probability_list = item.calculate_probability_count()
            if not probability_list:
                continue
            hints.append(self._hint(item.row, item.column, probability_list))
        return STATUS_SOLVED, hints

    def _deepseek(self, g: list[RevealedCheck], deep: int = 0) -> MineDP:
        if deep >= len(g):
            tdp: MineDP = {}
            for e in self._covered_check_tuple:
                if e.is_checked:
                    counter = Counter({e.mine_state: 1})
                    e.solve_count.update(counter)
                    tdp[(e.row, e.column)] = counter
            return tdp

        revealed_check: RevealedCheck = g[deep]
        covered_list = revealed_check.covered
        # 获取已设值的盖格作为前缀
        prefix = tuple(item.mine_state for item in covered_list if item.is_checked)
        # 查看记忆
        if prefix in self.dp[deep]:
            catch: MineDP = self.dp[deep][prefix]
            for loc, cnt in catch.items():
                self._covered_map[loc].solve_count.update(cnt)
            return catch
        # 周围格子数量
        n = len(covered_list)
        # 当前提示数字的模长平方
        norm_square = revealed_check.norm_square
        # 获取需要修改部分
        uncheck = tuple(item for item in covered_list if not item.is_checked)
        tdp = {}
        for comb in MINE_TABLE.prefix_query(n, norm_square, prefix):
            # 标记
            for mine_state, item in zip(comb, uncheck, strict=True):
                item.mine_state = mine_state
                item.is_checked = True

            # 计算
            res = self._deepseek(g, deep + 1)

            # 增量合并计数
            for key, cnt in res.items():
                tdp.setdefault(key, Counter()).update(cnt)

            # 还原
            for item in uncheck:
                item.is_checked = False

        # 记忆化
        self.dp[deep][prefix] = tdp

        return tdp
