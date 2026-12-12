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

                min_avg = float('inf')
                tr = None
                for r_item in tr_set:
                    avg = r_item.avg_comb_count()
                    if avg < min_avg:
                        min_avg = avg
                        tr = r_item

            if tg:
                revealed_group.append(tg)

        # 重置
        for e in self._covered_check_tuple:
            e.is_checked = False

        # 计算记忆项（要求顺序固定）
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
                item.memory = tuple(set(item.prefix) | key_need)
                key_need.update(item.prefix)

        # 重置
        for e in self._covered_check_tuple:
            e.is_checked = False

        # 前置空项（要求顺序固定）
        for g in revealed_group:
            empty: list[RevealedCheck] = []
            write = 0

            # 查找空项
            for item in g:
                if item.suffix:
                    g[write] = item
                    write += 1
                else:
                    empty.append(item)

            del g[write:]

            # 挂载
            wait_map = {}
            remaining = []
            # 倒排索引
            for i, item in enumerate(empty):
                remaining.append(len(item.prefix))

                for e in item.prefix:
                    wait_map.setdefault(e, []).append(i)

            for item in g:
                for e in item.covered:
                    for i in wait_map.pop(e, ()):
                        remaining[i] -= 1

                        if remaining[i] == 0:
                            item.extra.append(empty[i])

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

    @staticmethod
    def _validate_extra(revealed_check: RevealedCheck):
        for item in revealed_check.extra:
            if not item.is_satisfied():
                return False
        return True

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
        suffix = revealed_check.suffix
        tdp = {}
        success_cnt = 0
        for comb in MINE_TABLE.prefix_query(n, norm_square, prefix):
            # 标记
            for mine_state, item in zip(comb, suffix, strict=True):
                item.mine_state = mine_state

            # 校验挂载项
            if not self._validate_extra(revealed_check):
                continue

            # 计算
            success, res = self._deepseek(g, deep + 1)

            if success:
                # 通路计数
                success_cnt += success

                # 当前状态合并
                for item in suffix:
                    key = (item.row, item.column)
                    target = tdp.get(key)
                    if target is None:
                        target = tdp[key] = Counter()
                    target[item.mine_state] += success

                # 增量合并计数
                for key, cnt in res.items():
                    target = tdp.get(key)
                    if target is None:
                        target = tdp[key] = Counter()
                    target.update(cnt)

        # 记忆化
        self.dp[deep][memory] = success_cnt, tdp

        return success_cnt, tdp
