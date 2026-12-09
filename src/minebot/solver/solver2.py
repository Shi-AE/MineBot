from __future__ import annotations

from collections import Counter

from .base_solver import BaseSolver
from .types import SolverCellHint, RevealedCheck, MINE_TABLE
from ..constants import STATUS_SOLVED


class MineBotSolver(BaseSolver):

    def _solve(self) -> tuple[str, list[SolverCellHint]] | None:
        self._revealed_check_set = set(self._revealed_map.values())
        self._covered_check_tuple = tuple(self._covered_map.values())

        # 构建关联组
        revealed_group: list[list[RevealedCheck]] = []
        while self._revealed_check_set:
            tg: list[RevealedCheck] = []
            tr = next(iter(self._revealed_check_set), None)
            tr_set: set[RevealedCheck] = set()

            while tr:
                tg.append(tr)
                self._revealed_check_set.remove(tr)
                tr_set.discard(tr)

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

        # 计算记忆项
        for g in revealed_group:
            for item in g:
                covered_list = item.covered
                item.prefix = tuple(item for item in covered_list if item.is_checked)
                item.suffix = tuple(item for item in covered_list if not item.is_checked)
                for covered in covered_list:
                    covered.is_checked = True

            key_need = set()
            for item in reversed(g):
                key_need.difference_update(item.suffix)
                item.memory = tuple(item.prefix + tuple(key_need))
                key_need.update(item.prefix)

            # 重置
            for e in self._covered_check_tuple:
                e.is_checked = False

        for g in revealed_group:
            self.dp = tuple(dict() for _ in range(len(g)))
            _, res = self._deepseek(g)
            for key, cnt in res.items():
                self._covered_map[key].solve_count.update(cnt)

        # 构造提示
        hints = []
        for item in self._covered_check_tuple:
            # 计算概率
            probability_list = item.calculate_probability_count()
            if not probability_list:
                continue
            hints.append(self._hint(item.row, item.column, probability_list))
        return STATUS_SOLVED, hints

    def _deepseek(self, g: list[RevealedCheck], deep: int = 0):
        if deep >= len(g):
            return 1, {}

        revealed_check: RevealedCheck = g[deep]
        # 记忆项
        memory = tuple(item.mine_state for item in revealed_check.memory)
        # 查看记忆
        if memory in self.dp[deep]:
            return self.dp[deep][memory]
        # 获取已设值的盖格作为前缀
        prefix = tuple(item.mine_state for item in revealed_check.prefix)
        # 周围格子数量
        n = len(revealed_check.covered)
        # 当前提示数字的模长平方
        norm_square = revealed_check.norm_square
        # 获取需要修改部分
        suffix = tuple(item for item in revealed_check.suffix)
        tdp = {}
        success_cnt = 0
        for comb in MINE_TABLE.prefix_query(n, norm_square, prefix):
            # 标记
            for mine_state, item in zip(comb, suffix, strict=True):
                item.mine_state = mine_state
                item.is_checked = True

            # 计算
            success, res = self._deepseek(g, deep + 1)

            # 还原
            for item in suffix:
                item.is_checked = False

            if success:
                # 通路计数
                success_cnt += success

                # 当前状态合并
                for item in suffix:
                    tdp.setdefault((item.row, item.column), Counter())[item.mine_state] += success

                # 增量合并计数
                for key, cnt in res.items():
                    tdp.setdefault(key, Counter()).update(cnt)

        # 记忆化
        self.dp[deep][memory] = success_cnt, tdp

        return success_cnt, tdp
