import re

import pytest

import click


def _sections(output):
    """Split help output into (ordered headings, {heading: [stripped rows]})."""
    order = []
    sections = {}
    current = None
    for line in output.splitlines():
        if line and not line[0].isspace() and line.endswith(":"):
            current = line[:-1]
            order.append(current)
            sections[current] = []
        elif current is not None and line.strip():
            sections[current].append(line.strip())
    return order, sections


def _opt_names(rows):
    return [row.split()[0] for row in rows]


def test_default_is_none_and_value_is_stored():
    assert click.Option(["--x"]).help_section is None
    opt = click.Option(["--host"], help_section="Network")
    assert opt.help_section == "Network"


@pytest.mark.parametrize(
    ("value", "type_name"),
    [(123, "int"), (True, "bool"), (b"Net", "bytes"), (["Net"], "list")],
)
def test_non_string_raises_type_error(value, type_name):
    expected = f"'help_section' must be a str or None, not {type_name}."
    with pytest.raises(TypeError, match=re.escape(expected)):
        click.Option(["--x"], help_section=value)


def test_empty_string_raises_value_error():
    with pytest.raises(
        ValueError, match=re.escape("'help_section' must not be an empty string.")
    ):
        click.Option(["--x"], help_section="")

    with pytest.raises(ValueError, match="must not be an empty string"):

        @click.command()
        @click.option("--x", help_section="")
        def cli(x):
            pass


def test_info_dict_includes_help_section_only_when_set():
    assert "help_section" not in click.Option(["--x"]).to_info_dict()
    info = click.Option(["--host"], help_section="Network").to_info_dict()
    assert info["help_section"] == "Network"

    @click.command()
    @click.option("--host", help_section="Network")
    @click.option("--port")
    @click.argument("src")
    def cli(host, port, src):
        pass

    with click.Context(cli) as ctx:
        params = ctx.to_info_dict()["command"]["params"]
    by_name = {p["name"]: p for p in params}
    assert by_name["host"]["help_section"] == "Network"
    assert "help_section" not in by_name["port"]
    assert "help_section" not in by_name["src"]
    help_info = next(p for p in params if p["opts"] == ["--help"])
    assert "help_section" not in help_info


def test_argument_rejects_help_section():
    # Option accepts it ...
    assert click.Option(["--x"], help_section="A").help_section == "A"
    # ... but Argument does not.
    with pytest.raises(TypeError, match="help_section"):
        click.Argument(["src"], help_section="A")


def test_unsectioned_output_unchanged_and_layout_independent(runner):
    @click.command("cli")
    @click.option("--x", help="X help.")
    def plain(x):
        pass

    @click.command("cli")
    @click.option("--x", help="X help.")
    @click.option("--a-much-longer-option", help_section="Network", help="Long help.")
    def sectioned(x, a_much_longer_option):
        pass

    plain_out = runner.invoke(plain, ["--help"]).output
    sectioned_out = runner.invoke(sectioned, ["--help"]).output

    assert "--a-much-longer-option" not in plain_out
    assert sectioned_out.startswith(plain_out)
    rest = sectioned_out[len(plain_out) :]
    assert rest.lstrip("\n").startswith("Network:\n")
    assert "--a-much-longer-option TEXT  Long help." in rest


def test_each_section_laid_out_independently(runner):
    @click.command()
    @click.option("--x", help="X help.")
    @click.option("--p", help_section="Short", help="P help.")
    @click.option("--a-much-longer-option", help_section="Long", help="Long help.")
    def cli(**kwargs):
        pass

    out = runner.invoke(cli, ["--help"]).output
    assert "  --x TEXT  X help.\n" in out
    assert "  --p TEXT  P help.\n" in out
    assert "  --a-much-longer-option TEXT  Long help.\n" in out


def test_help_option_always_in_default_section(runner):
    @click.command()
    @click.option("--host", help_section="Network", help="Host.")
    @click.option("--port", help_section="Network", help="Port.")
    def cli(host, port):
        pass

    order, sections = _sections(runner.invoke(cli, ["--help"]).output)
    assert order == ["Options", "Network"]
    assert _opt_names(sections["Options"]) == ["--help"]
    assert _opt_names(sections["Network"]) == ["--host", "--port"]


def test_heading_is_exact_and_case_sensitive(runner):
    @click.command()
    @click.option("--a", help_section="Network")
    @click.option("--b", help_section="network")
    @click.option("--c", help_section="Advanced Settings")
    def cli(**kwargs):
        pass

    out = runner.invoke(cli, ["--help"]).output
    lines = out.splitlines()
    for heading in ("Network:", "network:", "Advanced Settings:"):
        assert lines.count(heading) == 1
    order, sections = _sections(out)
    assert order == ["Options", "Network", "network", "Advanced Settings"]
    assert _opt_names(sections["Network"]) == ["--a"]
    assert _opt_names(sections["network"]) == ["--b"]


def test_custom_sections_render_after_default_section(runner):
    @click.command()
    @click.option("--host", help_section="Network")
    @click.option("--verbose", is_flag=True)
    def cli(host, verbose):
        pass

    order, sections = _sections(runner.invoke(cli, ["--help"]).output)
    assert order == ["Options", "Network"]
    assert _opt_names(sections["Options"]) == ["--verbose", "--help"]
    assert _opt_names(sections["Network"]) == ["--host"]


def test_section_order_and_declaration_order(runner):
    @click.command()
    @click.option("--a", help_section="Beta")
    @click.option("--b", help_section="Alpha")
    @click.option("--c", help_section="Beta")
    @click.option("--d")
    @click.option("--e", help_section="Alpha")
    def cli(**kwargs):
        pass

    order, sections = _sections(runner.invoke(cli, ["--help"]).output)
    assert order == ["Options", "Beta", "Alpha"]
    assert _opt_names(sections["Options"]) == ["--d", "--help"]
    assert _opt_names(sections["Beta"]) == ["--a", "--c"]
    assert _opt_names(sections["Alpha"]) == ["--b", "--e"]


def test_hidden_options_do_not_affect_order(runner):
    @click.command()
    @click.option("--secret", hidden=True, help_section="Beta")
    @click.option("--a", help_section="Alpha")
    @click.option("--b", help_section="Beta")
    def cli(**kwargs):
        pass

    out = runner.invoke(cli, ["--help"]).output
    assert "--secret" not in out
    order, sections = _sections(out)
    assert order == ["Options", "Alpha", "Beta"]
    assert _opt_names(sections["Beta"]) == ["--b"]


def test_all_hidden_section_not_rendered(runner):
    @click.command()
    @click.option("--x", help_section="Network")
    @click.option("--s1", hidden=True, help_section="Secret")
    @click.option("--s2", hidden=True, help_section="Secret")
    def cli(**kwargs):
        pass

    out = runner.invoke(cli, ["--help"]).output
    assert "Secret:" not in out.splitlines()
    order, _ = _sections(out)
    assert order == ["Options", "Network"]


@pytest.mark.parametrize("hidden_unsectioned", [False, True])
def test_options_heading_omitted(hidden_unsectioned):
    params = [click.Option(["--host"], help_section="Network", help="Host.")]
    if hidden_unsectioned:
        params.append(click.Option(["--debug"], hidden=True))
    cli = click.Command("cli", params=params, add_help_option=False)

    out = cli.get_help(click.Context(cli, info_name="cli"))
    order, sections = _sections(out)
    assert "Options:" not in out.splitlines()
    assert order == ["Network"]
    assert _opt_names(sections["Network"]) == ["--host"]


def test_group_sections_before_commands(runner):
    @click.group()
    @click.option("--host", help_section="Network")
    @click.option("--verbose", is_flag=True)
    def cli(host, verbose):
        pass

    @cli.command()
    def sub():
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    order, sections = _sections(result.output)
    assert order == ["Options", "Network", "Commands"]
    assert _opt_names(sections["Network"]) == ["--host"]
    assert _opt_names(sections["Commands"]) == ["sub"]


def test_positional_arguments_section_unaffected(runner):
    @click.command()
    @click.argument("src", help="Source file.")
    @click.option("--host", help_section="Network", help="Host.")
    def cli(src, host):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    order, sections = _sections(result.output)
    assert order == ["Positional arguments", "Options", "Network"]
    assert sections["Positional arguments"] == ["SRC  Source file."]
    assert _opt_names(sections["Options"]) == ["--help"]
    assert _opt_names(sections["Network"]) == ["--host"]
