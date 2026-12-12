import bisect
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product

from ..constants import HINT_KINDS, RESULT_STATUSES, MineState, NormSquare

__all__ = (
    "HINT_KINDS",
    "RESULT_STATUSES",
    "SolverCellHint",
    "SolverOption",
    "SolverResult",
    "CoveredCheck",
    "RevealedCheck",
    "validate_result",
    "MINE_TABLE"
)


class MineTable:
    _instance = None
    table: dict[int, dict[int, list[tuple[MineState, ...]]]]

    def __new__(cls):
        if cls._instance is None:
            inst = super().__new__(cls)
            inst._build()
            cls._instance = inst
        return cls._instance

    def _build(self):
        self.table = {i: {ns.value: [] for ns in NormSquare} for i in range(1, 9)}
        # 构建表
        states = sorted(MineState)
        for n in range(1, 9):
            for comb in product(states, repeat=n):
                real_sum = 0
                imag_sum = 0
                for item in comb:
                    real, imag = item.value
                    real_sum += real
                    imag_sum += imag
                ns = real_sum ** 2 + imag_sum ** 2
                self.table[n][ns].append(comb)

    @lru_cache(maxsize=2048)
    def _get_range(self, n, ns, prefix):
        bucket = self.table[n][ns]
        prefix_len = len(prefix)
        l = bisect.bisect_left(bucket, prefix, key=lambda item: item[:prefix_len])
        r = bisect.bisect_right(bucket, prefix, key=lambda item: item[:prefix_len])
        return l, r

    @lru_cache(maxsize=2048)
    def avg_comb_count(self, n, ns, pl):
        counter = Counter()
        for comb in self.table[n][ns]:
            counter[comb[:pl]] += 1
        return sum(counter.values()) / len(counter)

    def prefix_query(self, n, ns, prefix: tuple[MineState, ...]) -> Iterator[tuple[MineState, ...]]:
        bucket = self.table[n][ns]
        prefix_len = len(prefix)
        l, r = self._get_range(n, ns, prefix)
        for i in range(l, r):
            yield bucket[i][prefix_len:]


MINE_TABLE = MineTable()


@dataclass(eq=False, repr=False)
class RevealedCheck:
    covered: list[CoveredCheck] = field(default_factory=list)
    norm_square: NormSquare = NormSquare.OPEN_INTEGER_0
    prefix: tuple[CoveredCheck, ...] = field(default_factory=tuple)
    suffix: tuple[CoveredCheck, ...] = field(default_factory=tuple)
    memory: tuple[CoveredCheck, ...] = field(default_factory=tuple)
    extra: list[RevealedCheck] = field(default_factory=list)

    def mark_count(self):
        count = 0
        for covered_item in self.covered:
            if covered_item.is_checked:
                count += 1
        return count

    def avg_comb_count(self):
        pl = sum(item.is_checked for item in self.covered)
        n = len(self.covered)
        ns = self.norm_square
        return  MINE_TABLE.avg_comb_count(n, ns, pl)


    def need_check(self) -> bool:
        for item in self.covered:
            if not item.is_checked:
                return False
        return True

    def is_satisfied(self):
        real_sum = 0
        imag_sum = 0
        for item in self.covered:
            real, imag = item.mine_state.value
            real_sum += real
            imag_sum += imag
        ns = real_sum ** 2 + imag_sum ** 2
        return ns == self.norm_square.value


@dataclass(eq=False, repr=False)
class CoveredCheck:
    row: int
    column: int
    revealed: list[RevealedCheck] = field(default_factory=list)
    mine_state: MineState = MineState.OPEN
    is_checked: bool = False
    solve_count: Counter[MineState] = field(default_factory=Counter)

    def check_valid(self) -> bool:
        for revealed_item in self.revealed:
            real_sum = 0
            imag_sum = 0
            if not revealed_item.need_check():
                continue
            for covered_item in revealed_item.covered:
                real, imag = covered_item.mine_state.value
                real_sum += real
                imag_sum += imag
            if real_sum ** 2 + imag_sum ** 2 != revealed_item.norm_square.value:
                return False
        return True

    def calculate_probability_count(self) -> list[tuple[MineState, float]]:
        total = sum(self.solve_count.values())
        return [(item, n / total) for item in MineState if (n := self.solve_count[item])]


@dataclass(frozen=True)
class SolverOption:
    kind: str
    probability: float


@dataclass(frozen=True)
class SolverCellHint:
    """单个格子的全部候选解释，按概率从高到低。"""

    row: int
    column: int
    options: tuple[SolverOption, ...]


@dataclass(frozen=True)
class SolverResult:
    """与计算时的棋盘标识绑定的求解答案。"""

    board_key: str
    rows: int
    columns: int
    status: str
    hints: tuple[SolverCellHint, ...]
    source: str = "solver"

    def to_qml(self) -> dict[str, object]:
        """展开为 SolverViewState 可用的 QVariant 字典。"""
        return {
            "board_key": self.board_key,
            "rows": self.rows,
            "columns": self.columns,
            "status": self.status,
            "source": self.source,
            "hints": [
                {
                    "row": hint.row,
                    "column": hint.column,
                    "options": [
                        {
                            "kind": option.kind,
                            "probability": option.probability,
                        }
                        for option in hint.options
                    ],
                }
                for hint in self.hints
            ],
        }


def validate_result(result: SolverResult) -> SolverResult:
    """在进入 UI 前拒绝格式非法的求解结果。"""
    if not result.board_key:
        raise ValueError("求解结果缺少 board_key")
    if result.status not in RESULT_STATUSES:
        raise ValueError(f"非法求解状态: {result.status}")
    if result.rows <= 0 or result.columns <= 0:
        raise ValueError("求解棋盘尺寸必须为正")

    seen: set[tuple[int, int]] = set()
    for hint in result.hints:
        if not 0 <= hint.row < result.rows:
            raise ValueError(f"求解行号越界: {hint.row}")
        if not 0 <= hint.column < result.columns:
            raise ValueError(f"求解列号越界: {hint.column}")
        if (hint.row, hint.column) in seen:
            raise ValueError(
                f"重复的求解提示: 行={hint.row}, 列={hint.column}"
            )
        seen.add((hint.row, hint.column))
        if not hint.options:
            raise ValueError(
                f"求解提示缺少候选: 行={hint.row}, 列={hint.column}"
            )
        for option in hint.options:
            if option.kind not in HINT_KINDS:
                raise ValueError(f"非法候选类型: {option.kind}")
            if not 0.0 <= option.probability <= 1.0:
                raise ValueError(
                    f"非法概率值: {option.probability}"
                )
    return result
