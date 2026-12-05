from __future__ import annotations

from abc import ABC, abstractmethod
from typing import cast

from .types import SolverCellHint, SolverOption, SolverResult, CoveredCheck, RevealedCheck
from ..constants import NormSquare, DIRECT8, MineState, UNREVEALED_KINDS


class BaseSolver(ABC):
    """统一棋盘准备和结果封装，子类只实现求解步骤。"""

    _grid: list[list[dict[str, object] | None]]
    _counters: list[dict[str, object]]
    _covered_map: dict[tuple[int, int], CoveredCheck]
    _revealed_map: dict[tuple[int, int], RevealedCheck]

    def __call__(self, snapshot: dict[str, object]) -> SolverResult | None:
        """每次棋盘变化被调用一次；返回 None 表示本帧不产出任何建议。"""
        board = self._board(snapshot)
        if board is None:
            return None

        rows = cast(int, board["rows"])
        columns = cast(int, board["columns"])
        self._grid, self._counters = self._parse(snapshot, board)
        self._covered_map = {}
        self._revealed_map = {}

        # 构建
        for row in range(rows):
            for column in range(columns):
                self._build_cell(row, column)

        outcome = self._solve()
        if outcome is None:
            return None
        status, hints = outcome
        return self._result(snapshot, status, hints)

    @abstractmethod
    def _solve(self) -> tuple[str, list[SolverCellHint]] | None:
        """使用已构建的棋盘求解，返回状态和提示，或返回 None。"""

    def _build_cell(self, row: int, column: int):
        kind = self._grid[row][column]["kind"]
        if not isinstance(kind, str):
            return
        if kind in UNREVEALED_KINDS:
            revealed = [
                self._get_revealed(dr, dc)
                for dr, dc in self._neighbors(row, column)
                if NormSquare.has_name(self._grid[dr][dc]["kind"])
            ]
            if revealed:
                covered = self._get_covered(row, column)
                covered.revealed = revealed
        elif NormSquare.has_name(kind):
            covered = [
                self._get_covered(dr, dc)
                for dr, dc in self._neighbors(row, column)
                if self._grid[dr][dc]["kind"] in UNREVEALED_KINDS
            ]
            if covered:
                revealed = self._get_revealed(row, column)
                revealed.covered = covered
                revealed.norm_square = NormSquare[kind]

    def _in_bounds(self, row: int, column: int) -> bool:
        return 0 <= row < len(self._grid) and 0 <= column < len(self._grid[row])

    def _neighbors(self, row: int, column: int):
        for dr, dc in DIRECT8:
            r, c = row + dr, column + dc
            if self._in_bounds(r, c):
                yield r, c

    def _get_covered(self, row: int, column: int) -> CoveredCheck:
        loc = (row, column)
        covered_check = self._covered_map.get(loc)
        if covered_check is not None:
            return covered_check
        covered_check = CoveredCheck(row, column)
        self._covered_map[loc] = covered_check
        return covered_check

    def _get_revealed(self, row: int, column: int) -> RevealedCheck:
        loc = (row, column)
        revealed_check = self._revealed_map.get(loc)
        if revealed_check is not None:
            return revealed_check
        revealed_check = RevealedCheck()
        self._revealed_map[loc] = revealed_check
        return revealed_check

    # ── 以下为输入解析辅助 ─────────────────────────

    @staticmethod
    def _board(snapshot: dict[str, object]) -> dict[str, object] | None:
        """校验快照形状；不完整时返回 None，本帧静默放弃。"""
        board = snapshot.get("board")
        if not isinstance(board, dict):
            return None
        rows = board.get("rows")
        columns = board.get("columns")
        if (
                not isinstance(rows, int)
                or isinstance(rows, bool)
                or not isinstance(columns, int)
                or isinstance(columns, bool)
        ):
            return None
        cells = board.get("cells")
        if rows <= 0 or columns <= 0 or not isinstance(cells, list):
            return None
        if len(cells) != rows * columns:
            return None

        seen: set[tuple[int, int]] = set()
        for cell in cells:
            if not isinstance(cell, dict):
                return None
            row = cell.get("row")
            column = cell.get("column")
            if (
                    not isinstance(row, int)
                    or isinstance(row, bool)
                    or not isinstance(column, int)
                    or isinstance(column, bool)
                    or not isinstance(cell.get("kind"), str)
            ):
                return None
            if not 0 <= row < rows or not 0 <= column < columns:
                return None
            location = (row, column)
            if location in seen:
                return None
            seen.add(location)
        return board

    def _parse(
            self,
            snapshot: dict[str, object],
            board: dict[str, object],
    ) -> tuple[list[list[dict[str, object] | None]], list[dict[str, object]]]:
        """把已校验的棋盘展开成 rows×columns 矩阵和余雷区数值列表。"""
        rows = cast(int, board["rows"])
        columns = cast(int, board["columns"])
        cells = cast(list[dict[str, object]], board["cells"])
        grid: list[list[dict[str, object] | None]] = [
            [None] * columns for _ in range(rows)
        ]
        for cell in cells:
            row = cast(int, cell["row"])
            column = cast(int, cell["column"])
            grid[row][column] = cell
        return grid, self._parse_counters(snapshot)

    def _parse_counters(self, snapshot: dict[str, object]) -> list[dict[str, object]]:
        """把四个余雷区解析成 (实部, 虚部) 数值，失败处为 None。"""
        parsed: list[dict[str, object]] = []
        counters = snapshot.get("counters", [])
        if not isinstance(counters, list):
            return parsed
        for counter in counters:
            if not isinstance(counter, dict):
                continue
            parsed.append(
                {
                    "flag_kind": counter.get("flag_kind"),
                    "value": self._counter_value(counter.get("display_text", "")),
                }
            )
        return parsed

    @staticmethod
    def _counter_value(display_text: object) -> tuple[int, int] | None:
        """把 LED 文本（如 -021 / 018i / -26i）解析成复数分量。

        空串或解析失败返回 None；三位数以内的文本必然匹配该格式。
        """
        if not isinstance(display_text, str):
            return None
        text = display_text.strip()
        if not text:
            return None
        try:
            if text.endswith("i"):
                imaginary = int(text[:-1] or "1")
                if imaginary == 0 and text[:-1] not in ("0", "+"):
                    return None
                return 0, imaginary
            return int(text), 0
        except ValueError:
            return None

    # ── 结果构造辅助 ─────────────────────────────────────────────

    @staticmethod
    def _hint(
            row: int,
            column: int,
            options: list[tuple[MineState, float]],
    ) -> SolverCellHint:
        """把 (类型, 概率) 列表转成 SolverCellHint，并按概率降序。"""
        ordered = sorted(options, key=lambda item: item[1], reverse=True)
        return SolverCellHint(
            row=row,
            column=column,
            options=tuple(SolverOption(state.name, probability) for state, probability in ordered),
        )

    @staticmethod
    def _result(
            snapshot: dict[str, object],
            status: str,
            hints: list[SolverCellHint],
    ) -> SolverResult:
        """统一构造 SolverResult；board_key 必须来自入参快照。"""
        board = snapshot["board"]
        assert isinstance(board, dict)
        board_key = cast(str, snapshot.get("board_key", ""))
        return SolverResult(
            board_key=board_key,
            rows=int(board["rows"]),
            columns=int(board["columns"]),
            status=status,
            hints=tuple(hints),
        )
