"""Tests for fetch_quarter_splits.py — game_id extraction and TS% computation."""

import pandas as pd
import pytest

import fetch_quarter_splits as fqs


class TestTsPct:
    def test_standard_calculation(self):
        ts = fqs._ts_pct(20, 15, 5)
        # 20 / (2 * (15 + 0.44*5)) = 20 / (2 * 17.2) = 20/34.4
        expected = 20 / (2 * (15 + 0.44 * 5))
        assert ts == pytest.approx(expected, rel=1e-4)

    def test_zero_attempts_returns_none(self):
        assert fqs._ts_pct(0, 0, 0) is None

    def test_zero_pts_returns_zero(self):
        ts = fqs._ts_pct(0, 10, 2)
        assert ts == pytest.approx(0.0, abs=1e-6)


class TestParseMp:
    def test_valid(self):
        assert fqs._parse_mp("30:00") == pytest.approx(30.0)

    def test_invalid_returns_none(self):
        assert fqs._parse_mp("Did Not Play") is None

    def test_none_returns_none(self):
        assert fqs._parse_mp(None) is None


class TestExtractGameId:
    def _home_row(self) -> pd.Series:
        return pd.Series(
            {
                "Date": pd.Timestamp("1999-03-15"),
                "Tm": "UTA",
                "Unnamed: 5": "",
                "Opp": "CHI",
            }
        )

    def _away_row(self) -> pd.Series:
        return pd.Series(
            {
                "Date": pd.Timestamp("1999-03-15"),
                "Tm": "UTA",
                "Unnamed: 5": "@",
                "Opp": "CHI",
            }
        )

    def test_home_game_id(self):
        gid = fqs._extract_game_id(self._home_row())
        assert gid == "199903150UTA"

    def test_away_game_id_uses_opponent(self):
        gid = fqs._extract_game_id(self._away_row())
        assert gid == "199903150CHI"

    def test_nan_date_returns_none(self):
        row = pd.Series({"Date": None, "Tm": "UTA", "Unnamed: 5": "", "Opp": "LAL"})
        assert fqs._extract_game_id(row) is None


class TestAgeRegime:
    def test_stockton_always_labeled(self):
        assert fqs._age_regime("stockjo01", 1997) == "stockton_34_40"
        assert fqs._age_regime("stockjo01", 2000) == "stockton_34_40"

    def test_other_player_not_stockton_label(self):
        regime = fqs._age_regime("diawbo01", 2008)
        assert "stockton" not in regime


class TestParsePbpQuarters:
    """Unit tests for the BRef play-by-play parser."""

    def _make_pbp_html(self, plays: list[str], quarters: int = 1) -> str:
        """Build minimal PBP HTML with given plays in quarter 1."""
        rows = [
            '<tr><td colspan="6">Start of 1st quarter</td></tr>',
        ]
        for play in plays:
            rows.append(f"<tr><td>11:59</td><td>{play}</td><td>0-0</td><td></td></tr>")
        table_html = f'<table id="pbp">{"".join(rows)}</table>'
        return f"<html><body>{table_html}</body></html>"

    def test_ft_made_counted(self):
        html = self._make_pbp_html(["John Stockton makes free throw 1 of 2"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 1
        assert rows[0]["FT"] == 1
        assert rows[0]["FTA"] == 1
        assert rows[0]["PTS"] == 1
        assert rows[0]["quarter"] == "1"

    def test_ft_missed_only_increments_fta(self):
        html = self._make_pbp_html(["John Stockton misses free throw 2 of 2"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["FT"] == 0
        assert rows[0]["FTA"] == 1

    def test_fg_made_increments_fga_and_pts(self):
        html = self._make_pbp_html(["John Stockton makes 2-pt jump shot from 15 ft"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["FGA"] == 1
        assert rows[0]["PTS"] == 2

    def test_three_pointer_scores_3(self):
        html = self._make_pbp_html(["John Stockton makes 3-pt jump shot from 24 ft"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["PTS"] == 3

    def test_turnover_counted(self):
        html = self._make_pbp_html(["Turnover by John Stockton (bad pass)"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["TOV"] == 1

    def test_other_player_ignored(self):
        html = self._make_pbp_html(["Karl Malone makes 2-pt jump shot from 12 ft"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 0

    def test_assist_no_fga_for_assister(self):
        """Player mentioned only in assist-by parenthetical must not receive FGA/PTS."""
        html = self._make_pbp_html(
            ["Karl Malone makes 2-pt jump shot from 14 ft (assist by John Stockton)"]
        )
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 1
        assert rows[0]["AST"] == 1
        assert rows[0]["FGA"] == 0
        assert rows[0]["PTS"] == 0

    def test_steal_no_tov_for_stealer(self):
        """Player mentioned only in steal-by parenthetical must not receive a TOV."""
        html = self._make_pbp_html(["Turnover by Karl Malone (steal by John Stockton)"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        tov_total = sum(r["TOV"] for r in rows)
        assert tov_total == 0

    def test_technical_ft_made_counted(self):
        """Technical free throw must increment FT, FTA, and PTS."""
        html = self._make_pbp_html(["John Stockton makes technical free throw"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 1
        assert rows[0]["FT"] == 1
        assert rows[0]["FTA"] == 1
        assert rows[0]["PTS"] == 1

    def test_technical_ft_missed_only_fta(self):
        """Missed technical free throw must increment only FTA."""
        html = self._make_pbp_html(["John Stockton misses technical free throw"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 1
        assert rows[0]["FT"] == 0
        assert rows[0]["FTA"] == 1

    def test_first_name_substring_no_fga(self):
        """'john' in last name 'johnson' must not credit Stockton (P6 regression)."""
        html = self._make_pbp_html(["Avery Johnson makes 2-pt jump shot from 12 ft"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        fga_total = sum(r["FGA"] for r in rows)
        assert fga_total == 0

    def test_first_name_standalone_no_collision(self):
        """'john starks' play must not credit Stockton whose first name is 'john'."""
        html = self._make_pbp_html(["John Starks makes 2-pt jump shot from 14 ft"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        fga_total = sum(r["FGA"] for r in rows)
        assert fga_total == 0

    def test_misses_three_pointer_fga_no_pts(self):
        """Missed 3-pt attempt must increment FGA and not PTS."""
        html = self._make_pbp_html(["John Stockton misses 3-pt jump shot from 26 ft"])
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 1
        assert rows[0]["FGA"] == 1
        assert rows[0]["PTS"] == 0

    def test_returns_empty_on_missing_table(self):
        html = "<html><body><p>No PBP table here</p></body></html>"
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows == []


class TestParsePbpMultiQuarter:
    """Multi-quarter and OT detection in the PBP parser."""

    def _make_multi_quarter_html(self) -> str:
        """Build PBP HTML with plays in Q1, Q3, Q4, and OT1."""
        rows = [
            '<tr><td colspan="6">Start of 1st quarter</td></tr>',
            "<tr><td>11:59</td><td>John Stockton makes free throw 1 of 2</td><td>0-1</td><td></td></tr>",
            '<tr><td colspan="6">Start of 2nd quarter</td></tr>',
            # No Stockton plays in Q2
            '<tr><td colspan="6">Start of 3rd quarter</td></tr>',
            "<tr><td>11:59</td><td>John Stockton makes 3-pt jump shot from 23 ft</td><td>60-65</td><td></td></tr>",
            '<tr><td colspan="6">Start of 4th quarter</td></tr>',
            "<tr><td>11:59</td><td>Turnover by John Stockton (bad pass)</td><td>80-82</td><td></td></tr>",
            '<tr><td colspan="6">Start of 1st overtime</td></tr>',
            "<tr><td>4:59</td><td>John Stockton makes 2-pt jump shot from 8 ft</td><td>95-95</td><td></td></tr>",
        ]
        table_html = f'<table id="pbp">{"".join(rows)}</table>'
        return f"<html><body>{table_html}</body></html>"

    def test_multiple_quarters_produce_multiple_rows(self):
        html = self._make_multi_quarter_html()
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        quarters = {r["quarter"] for r in rows}
        assert "1" in quarters
        assert "3" in quarters
        assert "4" in quarters

    def test_ot_quarter_detected(self):
        html = self._make_multi_quarter_html()
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        quarters = {r["quarter"] for r in rows}
        assert "OT1" in quarters

    def test_q2_missing_no_empty_row(self):
        """Quarter with no Stockton plays should produce no row (not an empty row)."""
        html = self._make_multi_quarter_html()
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        quarters = [r["quarter"] for r in rows]
        assert "2" not in quarters

    def test_q4_tov_counted(self):
        html = self._make_multi_quarter_html()
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        q4_rows = [r for r in rows if r["quarter"] == "4"]
        assert len(q4_rows) == 1
        assert q4_rows[0]["TOV"] == 1

    def test_ot_pts_counted(self):
        html = self._make_multi_quarter_html()
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        ot_rows = [r for r in rows if r["quarter"] == "OT1"]
        assert ot_rows[0]["PTS"] == 2


class TestPbpScoreMargin:
    """score_margin derived from the PBP running-score column (#61)."""

    def _make_scored_html(self, final_score: str = "88-95") -> str:
        rows = [
            '<tr><td colspan="6">Start of 1st quarter</td></tr>',
            "<tr><td>11:59</td><td>John Stockton makes free throw 1 of 2</td><td>0-1</td><td></td></tr>",
            '<tr><td colspan="6">Start of 4th quarter</td></tr>',
            f"<tr><td>0:01</td><td>John Stockton makes 2-pt jump shot from 8 ft</td><td>{final_score}</td><td></td></tr>",
        ]
        table_html = f'<table id="pbp">{"".join(rows)}</table>'
        return f"<html><body>{table_html}</body></html>"

    def test_margin_populated_on_pbp_rows(self):
        html = self._make_scored_html("88-95")
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 2
        assert all(r["score_margin"] == pytest.approx(7.0) for r in rows)

    def test_margin_is_absolute(self):
        html = self._make_scored_html("102-91")
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["score_margin"] == pytest.approx(11.0)

    def test_margin_uses_last_score(self):
        """Margin must come from the final score row, not an earlier one."""
        rows_html = [
            '<tr><td colspan="6">Start of 1st quarter</td></tr>',
            "<tr><td>11:59</td><td>John Stockton makes free throw 1 of 2</td><td>20-0</td><td></td></tr>",
            "<tr><td>0:01</td><td>Karl Malone makes 2-pt jump shot from 8 ft</td><td>97-99</td><td></td></tr>",
        ]
        html = f'<html><body><table id="pbp">{"".join(rows_html)}</table></body></html>'
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["score_margin"] == pytest.approx(2.0)

    def test_no_parseable_score_gives_none(self):
        rows_html = [
            '<tr><td colspan="6">Start of 1st quarter</td></tr>',
            "<tr><td>11:59</td><td>John Stockton makes free throw 1 of 2</td><td>n/a</td><td></td></tr>",
        ]
        html = f'<html><body><table id="pbp">{"".join(rows_html)}</table></body></html>'
        rows = fqs.parse_pbp_quarters(
            html, "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["score_margin"] is None


class TestRealSixColumnLayout:
    """Real BRef PBP rows have 6 cells: time | v_play | v_pts | score | h_pts | h_play.

    The pre-fix parser read tds[3] (the score cell) as the home play, silently
    dropping every home-team play and leaving score_margin unset.
    """

    def _make_html(self) -> str:
        rows = [
            '<tr><td colspan="6">Start of 1st quarter</td></tr>',
            "<tr><td>11:59</td><td></td><td></td><td>0-2</td><td>+2</td>"
            "<td>John Stockton makes 2-pt jump shot from 15 ft</td></tr>",
            "<tr><td>5:00</td><td>Grant Hill makes 3-pt jump shot from 24 ft</td><td>+3</td>"
            "<td>3-2</td><td></td><td></td></tr>",
            "<tr><td>0:01</td><td></td><td></td><td>97-99</td><td></td>"
            "<td>Defensive rebound by Team</td></tr>",
        ]
        table_html = f'<table id="pbp">{"".join(rows)}</table>'
        return f"<html><body>{table_html}</body></html>"

    def test_home_play_counted(self):
        rows = fqs.parse_pbp_quarters(
            self._make_html(), "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert len(rows) == 1
        assert rows[0]["FGA"] == 1
        assert rows[0]["PTS"] == 2

    def test_visitor_play_counted(self):
        rows = fqs.parse_pbp_quarters(
            self._make_html(), "hillgr01", "Grant Hill", "G1", 2000, None, "other"
        )
        assert len(rows) == 1
        assert rows[0]["FGA"] == 1
        assert rows[0]["PTS"] == 3

    def test_score_cell_not_misread_as_home_play(self):
        """The score cell (tds[3]) must never be fed to the play classifier."""
        rows = fqs.parse_pbp_quarters(
            self._make_html(), "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        # One 2-pt make only — no spurious increments from '0-2'/'3-2' cells
        assert rows[0]["FT"] == 0
        assert rows[0]["FTA"] == 0
        assert rows[0]["TOV"] == 0

    def test_margin_from_six_column_score(self):
        rows = fqs.parse_pbp_quarters(
            self._make_html(), "stockjo01", "John Stockton", "G1", 2000, None, "stockton_34_40"
        )
        assert rows[0]["score_margin"] == pytest.approx(2.0)


class TestParseSeasonRange:
    def test_valid_range(self):
        assert fqs._parse_season_range("1996-2003") == (1996, 2003)

    def test_single_year_raises(self):
        with pytest.raises(ValueError):
            fqs._parse_season_range("1996")

    def test_none_returns_none(self):
        assert fqs._parse_season_range(None) is None


class _Resp:
    """Minimal stand-in for requests.Response."""

    def __init__(self, status_code: int, text: str = "", headers: dict | None = None):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}


class TestFetchWithRetry404:
    """Issue #63: 404 paths must sleep before the box-score fallback fetch."""

    def test_404_sleeps_at_least_rate_limit(self, tmp_path, monkeypatch):
        monkeypatch.setattr(fqs.requests, "get", lambda *a, **k: _Resp(404))
        sleeps: list[float] = []
        monkeypatch.setattr(fqs.time, "sleep", sleeps.append)

        cache_path = tmp_path / "190001010UTA_pbp.html"
        result = fqs._fetch_with_retry(
            "https://example.test/pbp", {}, "190001010UTA", True, cache_path
        )

        assert result is None
        assert not cache_path.exists()
        assert sum(sleeps) >= fqs.RATE_LIMIT_SEC

    def test_404_makes_single_request(self, tmp_path, monkeypatch):
        calls: list[str] = []

        def fake_get(url, **kwargs):
            calls.append(url)
            return _Resp(404)

        monkeypatch.setattr(fqs.requests, "get", fake_get)
        monkeypatch.setattr(fqs.time, "sleep", lambda s: None)

        result = fqs._fetch_with_retry(
            "https://example.test/pbp", {}, "190001010UTA", True, tmp_path / "x.html"
        )
        assert result is None
        assert len(calls) == 1  # 404 is terminal — no retry storm

    def test_request_exception_retries(self, tmp_path, monkeypatch):
        """Transient connection resets (VPN rotation) must retry, not skip."""
        calls: list[int] = []

        def flaky_get(url, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise fqs.requests.RequestException("connection reset")
            return _Resp(200, text="<html>ok</html>")

        monkeypatch.setattr(fqs.requests, "get", flaky_get)
        monkeypatch.setattr(fqs.time, "sleep", lambda s: None)

        cache_path = tmp_path / "200301140UTA_pbp.html"
        result = fqs._fetch_with_retry(
            "https://example.test/pbp", {}, "200301140UTA", True, cache_path
        )
        assert result == "<html>ok</html>"
        assert len(calls) == 2
        assert cache_path.exists()


class TestForceReparse:
    """Issue #79: --force-reparse clears done_games without deleting the parquet."""

    def _setup(self, tmp_path, monkeypatch):
        monkeypatch.setattr(fqs, "DATA_DIR", tmp_path)
        existing = pd.DataFrame([{"player_id": "p1", "game_id": "G1", "FGA": 0}])
        existing.to_parquet(tmp_path / "out.parquet", index=False)
        index = pd.DataFrame(
            [
                {
                    "player_id": "p1",
                    "player_name": "P One",
                    "game_id": "G1",
                    "season": 2000,
                    "Date": pd.Timestamp("2000-01-01"),
                }
            ]
        )
        monkeypatch.setattr(fqs, "build_player_game_index", lambda *a, **k: index)
        seen: dict = {}

        def fake_fetch(grow, done_games, new_requests, cache_hits):
            seen["done_games"] = set(done_games)
            if (grow["player_id"], grow["game_id"]) in done_games:
                return [], 0, 0
            return [{"player_id": "p1", "game_id": "G1", "FGA": 5}], 0, 1

        monkeypatch.setattr(fqs, "_fetch_game_rows", fake_fetch)
        return seen

    def test_force_reparse_clears_done_games_and_overwrites(self, tmp_path, monkeypatch):
        seen = self._setup(tmp_path, monkeypatch)
        out = fqs.fetch_quarter_splits(["p1"], "out.parquet", None, force_reparse=True)
        assert seen["done_games"] == set()
        # Re-parsed row replaces the stale one instead of duplicating it
        assert len(out) == 1
        assert out.iloc[0]["FGA"] == 5

    def test_default_respects_done_games(self, tmp_path, monkeypatch):
        seen = self._setup(tmp_path, monkeypatch)
        out = fqs.fetch_quarter_splits(["p1"], "out.parquet", None)
        assert seen["done_games"] == {("p1", "G1")}
        assert len(out) == 1
        assert out.iloc[0]["FGA"] == 0  # stale row kept; nothing re-fetched
