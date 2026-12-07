"""Tests for the `test@unattended` pytest groups of the toolkit."""

from mcp_tools_py.toolkit import UNATTENDED_EXCLUDED_MARKERS
from mcp_tools_py.toolkit_pytest import unattended_groups


class TestUnattendedGroups:
    """`unattended_groups` plans one unit group plus one per integration marker."""

    def test_no_registered_markers_gives_only_unit_group(self) -> None:
        groups = unattended_groups([], UNATTENDED_EXCLUDED_MARKERS)

        assert groups == [("unit", UNATTENDED_EXCLUDED_MARKERS)]

    def test_groups_follow_registered_order_with_unit_first(self) -> None:
        groups = unattended_groups(
            ["integration", "git_integration", "llm_integration", "slow"],
            ["not llm_integration"],
        )

        assert groups == [
            (
                "unit",
                ["not integration", "not git_integration", "not llm_integration"],
            ),
            ("integration", ["integration", "not llm_integration"]),
            (
                "git_integration",
                ["git_integration", "not llm_integration", "not integration"],
            ),
        ]

    def test_later_group_excludes_every_earlier_marker_group(self) -> None:
        groups = unattended_groups(
            ["a_integration", "b_integration", "c_integration"], []
        )

        assert groups[1] == ("a_integration", ["a_integration"])
        assert groups[2] == ("b_integration", ["b_integration", "not a_integration"])
        assert groups[3] == (
            "c_integration",
            ["c_integration", "not a_integration", "not b_integration"],
        )

    def test_registered_excluded_marker_gets_no_group_and_one_unit_entry(
        self,
    ) -> None:
        groups = unattended_groups(
            ["llm_integration", "integration"], ["not llm_integration"]
        )

        assert [name for name, _ in groups] == ["unit", "integration"]
        unit_markers = groups[0][1]
        assert unit_markers.count("not llm_integration") == 1
        assert unit_markers == ["not integration", "not llm_integration"]

    def test_unregistered_excluded_marker_stays_in_every_filter(self) -> None:
        groups = unattended_groups(
            ["integration", "git_integration"], ["not jenkins_integration"]
        )

        assert len(groups) == 3
        for _, markers in groups:
            assert "not jenkins_integration" in markers

    def test_duplicate_registered_names_give_one_group(self) -> None:
        groups = unattended_groups(["integration", "integration"], [])

        assert groups == [
            ("unit", ["not integration"]),
            ("integration", ["integration"]),
        ]

    def test_non_integration_markers_give_no_group_or_unit_entry(self) -> None:
        groups = unattended_groups(["slow", "skip"], ["not llm_integration"])

        assert groups == [("unit", ["not llm_integration"])]
