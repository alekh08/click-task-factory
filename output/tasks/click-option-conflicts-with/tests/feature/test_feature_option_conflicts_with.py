import pytest

import click

ARGUMENT_MESSAGE = (
    "'conflicts_with' is not supported for arguments. Declare the conflict on"
    " an option instead."
)


def _json_csv_cli(calls=None, json_kwargs=None, csv_kwargs=None):
    json_kwargs = json_kwargs or {}
    csv_kwargs = csv_kwargs or {}

    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, **json_kwargs)
    @click.option("--csv", "fmt_csv", is_flag=True, **csv_kwargs)
    def cli(fmt_json, fmt_csv):
        if calls is not None:
            calls.append((fmt_json, fmt_csv))
        click.echo(f"json={fmt_json} csv={fmt_csv}")

    return cli


def test_conflict_is_usage_error_and_callback_not_invoked(runner):
    calls = []
    cli = _json_csv_cli(calls, json_kwargs={"conflicts_with": ["fmt_csv"]})

    result = runner.invoke(cli, ["--csv", "--json"])

    assert result.exit_code == 2
    assert "Error: '--json' cannot be used together with '--csv'.\n" in result.output
    assert calls == []


def test_conflict_raises_usage_error_non_standalone():
    cli = _json_csv_cli(json_kwargs={"conflicts_with": "fmt_csv"})

    with pytest.raises(click.UsageError) as exc_info:
        cli.main(["--json", "--csv"], prog_name="cli", standalone_mode=False)

    assert exc_info.value.exit_code == 2
    assert (
        exc_info.value.format_message()
        == "'--json' cannot be used together with '--csv'."
    )


@pytest.mark.parametrize("value", ["fmt_csv", ["fmt_csv"], ("fmt_csv",)])
def test_conflicts_with_stored_as_tuple_and_single_use_ok(runner, value):
    opt = click.Option(["--json", "fmt_json"], is_flag=True, conflicts_with=value)
    assert opt.conflicts_with == ("fmt_csv",)

    cli = _json_csv_cli(json_kwargs={"conflicts_with": value})

    for args, expected in [
        (["--json"], "json=True csv=False\n"),
        (["--csv"], "json=False csv=True\n"),
        ([], "json=False csv=False\n"),
    ]:
        result = runner.invoke(cli, args)
        assert result.exit_code == 0, result.output
        assert result.output == expected


@pytest.mark.parametrize("declare_on", ["json", "csv"])
def test_symmetric_and_earlier_declared_named_first(runner, declare_on):
    if declare_on == "json":
        cli = _json_csv_cli(json_kwargs={"conflicts_with": "fmt_csv"})
    else:
        cli = _json_csv_cli(csv_kwargs={"conflicts_with": "fmt_json"})

    result = runner.invoke(cli, ["--csv", "--json"])

    assert result.exit_code == 2
    assert "'--json' cannot be used together with '--csv'." in result.output
    assert "'--csv' cannot be used together with '--json'." not in result.output


def test_message_uses_error_hint_with_all_opts(runner):
    @click.command()
    @click.option("-j", "--json", "fmt_json", is_flag=True)
    @click.option("-c", "--csv", "fmt_csv", is_flag=True, conflicts_with="fmt_json")
    def cli(fmt_json, fmt_csv):
        pass

    result = runner.invoke(cli, ["-c", "-j"])

    assert result.exit_code == 2
    assert (
        "Error: '-j' / '--json' cannot be used together with '-c' / '--csv'."
        in result.output
    )


@pytest.mark.parametrize("argument_first", [False, True])
def test_argument_target(runner, argument_first):
    def cmd(stdin, src):
        click.echo(f"stdin={stdin} src={src}")

    opt = click.option("--stdin", is_flag=True, conflicts_with="src")
    arg = click.argument("src", required=False)

    if argument_first:
        cli = click.command()(arg(opt(cmd)))
        expected = "'[SRC]' cannot be used together with '--stdin'."
    else:
        cli = click.command()(opt(arg(cmd)))
        expected = "'--stdin' cannot be used together with '[SRC]'."

    result = runner.invoke(cli, ["--stdin", "file.txt"])
    assert result.exit_code == 2
    assert expected in result.output

    result = runner.invoke(cli, ["file.txt"])
    assert result.exit_code == 0
    assert result.output == "stdin=False src=file.txt\n"

    result = runner.invoke(cli, ["--stdin"])
    assert result.exit_code == 0
    assert result.output == "stdin=True src=None\n"


@pytest.mark.parametrize("mode", ["envvar", "auto_envvar_prefix"])
def test_environment_counts_as_provided(runner, mode):
    json_kwargs = {"conflicts_with": "fmt_csv"}
    extra = {}

    if mode == "envvar":
        json_kwargs["envvar"] = "MYAPP_JSON"
        env = {"MYAPP_JSON": "1"}
    else:
        env = {"APP_FMT_JSON": "1"}
        extra["auto_envvar_prefix"] = "APP"

    cli = _json_csv_cli(json_kwargs=json_kwargs)

    result = runner.invoke(cli, ["--csv"], env=env, **extra)
    assert result.exit_code == 2
    assert "'--json' cannot be used together with '--csv'." in result.output

    result = runner.invoke(cli, [], env=env, **extra)
    assert result.exit_code == 0
    assert result.output == "json=True csv=False\n"


def test_default_does_not_conflict(runner):
    cli = _json_csv_cli(
        json_kwargs={"conflicts_with": "fmt_csv"}, csv_kwargs={"default": True}
    )

    result = runner.invoke(cli, ["--json"])

    assert result.exit_code == 0, result.output
    assert result.output == "json=True csv=True\n"


def test_default_map_does_not_conflict(runner):
    cli = _json_csv_cli(json_kwargs={"conflicts_with": "fmt_csv"})

    result = runner.invoke(cli, ["--json"], default_map={"fmt_csv": True})

    assert result.exit_code == 0, result.output
    assert result.output == "json=True csv=True\n"


def test_prompt_does_not_conflict(runner):
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True)
    @click.option("--name", prompt=True, conflicts_with="fmt_json")
    def cli(fmt_json, name):
        click.echo(f"json={fmt_json} name={name}")

    result = runner.invoke(cli, ["--json"], input="bob\n")
    assert result.exit_code == 0, result.output
    assert "json=True name=bob" in result.output

    result = runner.invoke(cli, ["--json", "--name", "bob"])
    assert result.exit_code == 2
    assert "'--json' cannot be used together with '--name'." in result.output


@pytest.mark.parametrize("flag", ["--color", "--no-color"])
def test_both_flag_forms_count(runner, flag):
    @click.command()
    @click.option("--color/--no-color", default=True, conflicts_with="plain")
    @click.option("--plain", is_flag=True)
    def cli(color, plain):
        click.echo(f"color={color} plain={plain}")

    result = runner.invoke(cli, [flag, "--plain"])
    assert result.exit_code == 2
    assert "'--color' cannot be used together with '--plain'." in result.output

    result = runner.invoke(cli, ["--plain"])
    assert result.exit_code == 0
    assert result.output == "color=True plain=True\n"


def test_multiple_option_given_once_is_provided(runner):
    @click.command()
    @click.option("--tag", multiple=True, conflicts_with="all_tags")
    @click.option("--all", "all_tags", is_flag=True)
    def cli(tag, all_tags):
        click.echo(f"tag={list(tag)} all={all_tags}")

    result = runner.invoke(cli, ["--tag", "x", "--all"])
    assert result.exit_code == 2
    assert "'--tag' cannot be used together with '--all'." in result.output

    result = runner.invoke(cli, ["--all"])
    assert result.exit_code == 0
    assert result.output == "tag=[] all=True\n"

    result = runner.invoke(cli, ["--tag", "x", "--tag", "y"])
    assert result.exit_code == 0
    assert result.output == "tag=['x', 'y'] all=False\n"


def test_only_first_pair_in_declaration_order_reported(runner):
    @click.command()
    @click.option("--a", is_flag=True, conflicts_with=["c"])
    @click.option("--b", is_flag=True, conflicts_with=["a"])
    @click.option("--c", is_flag=True)
    def cli(a, b, c):
        pass

    result = runner.invoke(cli, ["--c", "--b", "--a"])
    assert result.exit_code == 2
    assert "Error: '--a' cannot be used together with '--b'." in result.output
    assert result.output.count("cannot be used together") == 1

    result = runner.invoke(cli, ["--c", "--a"])
    assert result.exit_code == 2
    assert "Error: '--a' cannot be used together with '--c'." in result.output

    result = runner.invoke(cli, ["--b", "--c"])
    assert result.exit_code == 0


@pytest.mark.parametrize("eager", ["help", "version"])
def test_eager_options_exit_first(runner, eager):
    @click.command()
    @click.version_option("1.2.3", prog_name="tool")
    @click.option("--json", "fmt_json", is_flag=True, conflicts_with="fmt_csv")
    @click.option("--csv", "fmt_csv", is_flag=True)
    @click.option("--bad", is_flag=True, conflicts_with="does_not_exist")
    def cli(fmt_json, fmt_csv, bad):
        pass

    result = runner.invoke(cli, ["--json", "--csv", f"--{eager}"])

    assert result.exit_code == 0
    assert result.exception is None
    assert "cannot be used together" not in result.output
    if eager == "help":
        assert "Usage:" in result.output
    else:
        assert "1.2.3" in result.output


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (
            "fmt_xml",
            "Option '--json' lists unknown parameter 'fmt_xml' in 'conflicts_with'.",
        ),
        (
            "fmt_json",
            "Option '--json' cannot list its own name 'fmt_json' in"
            " 'conflicts_with'.",
        ),
        (
            "--csv",
            "Option '--json' lists unknown parameter '--csv' in 'conflicts_with'.",
        ),
    ],
)
def test_invalid_names_raise_value_error(target, expected):
    cli = _json_csv_cli(json_kwargs={"conflicts_with": ["fmt_csv", target]})

    with pytest.raises(ValueError) as exc_info:
        cli.make_context("cli", [])

    assert not isinstance(exc_info.value, click.UsageError)
    assert str(exc_info.value) == expected


def test_resilient_parsing_skips_check_and_validation():
    cli = _json_csv_cli(json_kwargs={"conflicts_with": "fmt_csv"})

    ctx = cli.make_context("cli", ["--json", "--csv"], resilient_parsing=True)
    assert ctx.params == {"fmt_json": True, "fmt_csv": True}

    bad = _json_csv_cli(json_kwargs={"conflicts_with": ["fmt_csv", "fmt_xml"]})
    ctx = bad.make_context("cli", ["--json", "--csv"], resilient_parsing=True)
    assert ctx.params == {"fmt_json": True, "fmt_csv": True}

    with pytest.raises(click.UsageError):
        cli.make_context("cli", ["--json", "--csv"])

    with pytest.raises(ValueError):
        bad.make_context("cli", [])


def test_conflict_reported_before_extra_arguments(runner):
    cli = _json_csv_cli(json_kwargs={"conflicts_with": "fmt_csv"})

    result = runner.invoke(cli, ["--json", "--csv", "extra"])
    assert result.exit_code == 2
    assert "Error: '--json' cannot be used together with '--csv'." in result.output
    assert "unexpected extra argument" not in result.output

    result = runner.invoke(cli, ["--json", "extra"])
    assert result.exit_code == 2
    assert "Got unexpected extra argument (extra)" in result.output
    assert "cannot be used together" not in result.output


@pytest.mark.parametrize("declare_on", ["plain", "csv"])
@pytest.mark.parametrize("given", ["--json", "--csv"])
def test_shared_name_represented_by_first_declared(runner, declare_on, given):
    plain_kwargs = {"conflicts_with": "fmt"} if declare_on == "plain" else {}
    csv_kwargs = {"conflicts_with": "plain"} if declare_on == "csv" else {}

    @click.command()
    @click.option("--json", "fmt", flag_value="json")
    @click.option("--csv", "fmt", flag_value="csv", **csv_kwargs)
    @click.option("--plain", is_flag=True, **plain_kwargs)
    def cli(fmt, plain):
        click.echo(f"fmt={fmt} plain={plain}")

    result = runner.invoke(cli, [given, "--plain"])
    assert result.exit_code == 2
    assert "Error: '--json' cannot be used together with '--plain'." in result.output
    assert "'--csv' cannot be used together" not in result.output

    result = runner.invoke(cli, [given])
    assert result.exit_code == 0, result.output
    assert result.output == f"fmt={given[2:]} plain=False\n"

    result = runner.invoke(cli, ["--plain"])
    assert result.exit_code == 0, result.output
    assert result.output == "fmt=None plain=True\n"


def test_info_dict():
    opt = click.Option(["--a"], conflicts_with=["y", "x"])
    assert opt.conflicts_with == ("y", "x")
    assert opt.to_info_dict()["conflicts_with"] == ["y", "x"]

    single = click.Option(["--s"], conflicts_with="x")
    assert single.to_info_dict()["conflicts_with"] == ["x"]

    plain = click.Option(["--b"])
    assert plain.conflicts_with == ()
    assert "conflicts_with" not in plain.to_info_dict()

    cmd = click.Command("cli", params=[opt, click.Option(["--x"]), plain])
    with click.Context(cmd) as ctx:
        info = ctx.to_info_dict()
    params = {p["name"]: p for p in info["command"]["params"]}
    assert params["a"]["conflicts_with"] == ["y", "x"]
    assert "conflicts_with" not in params["x"]
    assert "conflicts_with" not in params["b"]


def test_argument_rejects_conflicts_with():
    with pytest.raises(TypeError) as exc_info:
        click.Argument(["src"], conflicts_with="a")

    assert str(exc_info.value) == ARGUMENT_MESSAGE

    def cmd(src):
        pass

    with pytest.raises(TypeError) as exc_info:
        click.argument("src", conflicts_with=["a"])(cmd)

    assert str(exc_info.value) == ARGUMENT_MESSAGE


def test_unrelated_options_combine_freely(runner):
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, conflicts_with="fmt_csv")
    @click.option("--csv", "fmt_csv", is_flag=True)
    @click.option("--verbose", is_flag=True)
    def cli(fmt_json, fmt_csv, verbose):
        click.echo(f"json={fmt_json} csv={fmt_csv} verbose={verbose}")

    assert cli.params[2].conflicts_with == ()

    result = runner.invoke(cli, ["--verbose", "--json"])
    assert result.exit_code == 0
    assert result.output == "json=True csv=False verbose=True\n"

    result = runner.invoke(cli, ["--csv", "--verbose"])
    assert result.exit_code == 0
    assert result.output == "json=False csv=True verbose=True\n"


def test_group_option_conflict_stops_before_subcommand(runner):
    calls = []

    @click.group()
    @click.option("--quiet", is_flag=True, conflicts_with="verbose")
    @click.option("--verbose", is_flag=True)
    def grp(quiet, verbose):
        calls.append("group")

    @grp.command()
    def sub():
        calls.append("sub")

    result = runner.invoke(grp, ["--verbose", "--quiet", "sub"])
    assert result.exit_code == 2
    assert "'--quiet' cannot be used together with '--verbose'." in result.output
    assert calls == []

    result = runner.invoke(grp, ["--quiet", "sub"])
    assert result.exit_code == 0
    assert calls == ["group", "sub"]
