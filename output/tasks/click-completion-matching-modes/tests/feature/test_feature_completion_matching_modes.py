import pytest

import click


def _items(cli, args, incomplete):
    from click.shell_completion import ShellComplete

    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    return comp.get_completions(args, incomplete)


def _complete(cli, args, incomplete):
    return [item.value for item in _items(cli, args, incomplete)]


def _message(value):
    return (
        "completion_matching must be one of 'prefix', 'substring',"
        f" 'subsequence', got {value!r}."
    )


COMMAND_NAMES = ["cfg", "config", "configure", "deploy", "reconfig", "show-config"]


def _config_group(mode):
    cli = click.Group("cli", context_settings={"completion_matching": mode})
    for name in COMMAND_NAMES:
        cli.add_command(click.Command(name))
    cli.add_command(click.Command("secret-config", hidden=True))
    return cli


def test_default_is_prefix_and_none_inherits():
    cli = click.Group("cli")
    ctx = click.Context(cli)
    assert ctx.completion_matching == "prefix"
    assert click.Context(cli, completion_matching=None).completion_matching == (
        "prefix"
    )

    child = click.Context(click.Command("sub"), parent=ctx, info_name="sub")
    assert child.completion_matching == "prefix"

    root = click.Context(cli, completion_matching="subsequence")
    inherited = click.Context(click.Command("sub"), parent=root, info_name="sub")
    assert inherited.completion_matching == "subsequence"

    overridden = click.Context(
        click.Command("sub"),
        parent=root,
        info_name="sub",
        completion_matching="substring",
    )
    assert overridden.completion_matching == "substring"
    assert root.completion_matching == "subsequence"


@pytest.mark.parametrize("value", ["fuzzy", "Prefix", "SUBSTRING", "", 1])
def test_invalid_value_raises_on_context_creation(value):
    with pytest.raises(ValueError) as exc_info:
        click.Context(click.Command("cli"), completion_matching=value)

    assert str(exc_info.value) == _message(value)

    parent = click.Context(click.Group("cli"), completion_matching="substring")
    with pytest.raises(ValueError) as exc_info:
        click.Context(click.Command("sub"), parent=parent, completion_matching=value)

    assert str(exc_info.value) == _message(value)


@pytest.mark.parametrize("value", ["fuzzy", "Subsequence"])
def test_invalid_value_from_context_settings(value):
    cmd = click.Command("cli", context_settings={"completion_matching": value})

    with pytest.raises(ValueError) as exc_info:
        cmd.make_context("cli", [])

    assert str(exc_info.value) == _message(value)


@pytest.mark.parametrize(
    ("mode", "incomplete", "expected"),
    [
        ("prefix", "cfg", ["cfg"]),
        ("substring", "cfg", ["cfg"]),
        ("subsequence", "cfg", ["cfg", "config", "configure", "reconfig", "show-config"]),
        ("prefix", "con", ["config", "configure"]),
        ("substring", "con", ["config", "configure", "reconfig", "show-config"]),
        ("prefix", "fig", []),
        ("substring", "fig", ["config", "configure", "reconfig", "show-config"]),
        ("subsequence", "oo", ["show-config"]),
        ("subsequence", "gfc", []),
        ("substring", "CON", []),
        ("subsequence", "CFG", []),
    ],
)
def test_group_subcommand_matching(mode, incomplete, expected):
    cli = _config_group(mode)
    assert _complete(cli, [], incomplete) == expected


@pytest.mark.parametrize(("mode", "incomplete"), [("substring", "config"), ("subsequence", "cfg")])
def test_order_follows_list_commands_not_match_quality(mode, incomplete):
    class DeclaredOrderGroup(click.Group):
        def list_commands(self, ctx):
            return list(self.commands)

    cli = DeclaredOrderGroup("cli", context_settings={"completion_matching": mode})
    for name in ["show-config", "config", "my-config", "deploy"]:
        cli.add_command(click.Command(name))

    assert _complete(cli, [], incomplete) == ["show-config", "config", "my-config"]


@pytest.mark.parametrize("mode", ["prefix", "substring", "subsequence"])
def test_empty_incomplete_matches_all(mode):
    cli = _config_group(mode)
    assert _complete(cli, [], "") == COMMAND_NAMES

    @click.command(context_settings={"completion_matching": mode})
    @click.argument("env", type=click.Choice(["dev", "prod", "staging"]))
    def cmd(env):
        pass

    assert _complete(cmd, [], "") == ["dev", "prod", "staging"]


@pytest.mark.parametrize(
    ("mode", "incomplete", "expected"),
    [
        ("prefix", "-col", []),
        ("substring", "-col", ["--color", "--no-color"]),
        ("subsequence", "-col", ["--color", "--no-color"]),
        ("prefix", "-v", ["-v"]),
        ("substring", "-v", ["--verbose", "-v"]),
        ("substring", "--vb", []),
        ("subsequence", "--vb", ["--verbose"]),
        ("substring", "-COL", []),
    ],
)
def test_option_name_matching(mode, incomplete, expected):
    @click.command(context_settings={"completion_matching": mode})
    @click.option("--color/--no-color")
    @click.option("--verbose", "-v", is_flag=True)
    @click.option("--col-secret", hidden=True)
    def cli(color, verbose, col_secret):
        pass

    assert _complete(cli, [], incomplete) == expected


def test_options_already_given_still_excluded():
    @click.command(context_settings={"completion_matching": "subsequence"})
    @click.option("--name")
    @click.option("--tag", multiple=True)
    @click.option("--note")
    def cli(name, tag, note):
        pass

    assert _complete(cli, ["--name", "x"], "-n") == ["--note"]
    assert _complete(cli, ["--name", "x", "--tag", "a"], "-t") == ["--tag", "--note"]


CHOICES = ["dev-east", "prod-east", "staging", "prod-west"]


@pytest.mark.parametrize(
    ("mode", "case_sensitive", "incomplete", "expected"),
    [
        ("prefix", True, "prod", ["prod-east", "prod-west"]),
        ("prefix", True, "east", []),
        ("substring", True, "east", ["dev-east", "prod-east"]),
        ("substring", True, "pe", []),
        ("substring", True, "EAST", []),
        ("substring", False, "EAST", ["dev-east", "prod-east"]),
        ("subsequence", True, "pe", ["prod-east", "prod-west"]),
        ("subsequence", True, "PE", []),
        ("subsequence", False, "PE", ["prod-east", "prod-west"]),
        ("subsequence", True, "sg", ["staging"]),
    ],
)
def test_choice_matching(mode, case_sensitive, incomplete, expected):
    @click.command(context_settings={"completion_matching": mode})
    @click.option("--env", type=click.Choice(CHOICES, case_sensitive=case_sensitive))
    def cli(env):
        pass

    assert _complete(cli, ["--env"], incomplete) == expected


def test_file_and_path_completions_not_filtered():
    @click.command(context_settings={"completion_matching": "subsequence"})
    @click.option("--out", type=click.File("w"))
    @click.option("--dir", "dir_", type=click.Path(file_okay=False))
    def cli(out, dir_):
        pass

    out_items = _items(cli, ["--out"], "xyz")
    assert [(i.value, i.type) for i in out_items] == [("xyz", "file")]

    dir_items = _items(cli, ["--dir"], "xyz")
    assert [(i.value, i.type) for i in dir_items] == [("xyz", "dir")]


def test_custom_shell_complete_not_filtered():
    def complete(ctx, param, incomplete):
        return ["alpha", "beta", "gamma"]

    @click.command(context_settings={"completion_matching": "substring"})
    @click.option("--x", shell_complete=complete)
    def cli(x):
        pass

    assert _complete(cli, ["--x"], "zz") == ["alpha", "beta", "gamma"]


def test_setting_inherited_and_overridden_by_subgroups():
    @click.group(context_settings={"completion_matching": "substring"})
    def cli():
        pass

    @cli.group()
    def db():
        pass

    @db.command("config")
    def db_config():
        pass

    @db.command("show-config")
    def db_show_config():
        pass

    @cli.group(context_settings={"completion_matching": "prefix"})
    def net():
        pass

    @net.command("config")
    def net_config():
        pass

    @net.command("show-config")
    def net_show_config():
        pass

    assert _complete(cli, [], "e") == ["net"]
    assert _complete(cli, ["db"], "fig") == ["config", "show-config"]
    assert _complete(cli, ["net"], "fig") == []
    assert _complete(cli, ["net"], "con") == ["config"]


def test_root_prefix_subgroup_subsequence():
    root = click.Group("root")
    sub = click.Group("sub", context_settings={"completion_matching": "subsequence"})
    sub.add_command(click.Command("show-config"))
    sub.add_command(click.Command("deploy"))
    root.add_command(sub)
    root.add_command(click.Command("other-sub"))

    assert _complete(root, ["sub"], "sc") == ["show-config"]
    assert _complete(root, [], "sb") == []


def test_chained_sibling_commands_use_matching():
    cli = click.Group(
        "cli",
        chain=True,
        context_settings={"completion_matching": "substring"},
        commands=[
            click.Command("config"),
            click.Command("deploy"),
            click.Command("show-config"),
        ],
    )

    assert _complete(cli, ["deploy"], "fig") == ["config", "show-config"]


def test_bash_completion_end_to_end(runner):
    @click.group(context_settings={"completion_matching": "substring"})
    def cli():
        pass

    @cli.command("show-config")
    def show_config():
        pass

    @cli.command("config")
    def config():
        pass

    @cli.command("deploy")
    def deploy():
        pass

    result = runner.invoke(
        cli,
        env={
            "_CLI_COMPLETE": "bash_complete",
            "COMP_WORDS": "cli fig",
            "COMP_CWORD": "1",
        },
    )
    assert result.exit_code == 0
    assert result.output == "plain,config\nplain,show-config\n"
