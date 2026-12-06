import pytest

import click


def _byte_size(**kwargs):
    return click.ByteSize(**kwargs)


def _error_message(type_, value):
    with pytest.raises(click.BadParameter) as excinfo:
        type_.convert(value, None, None)
    return excinfo.value.message


def test_name_metadata_and_info_dict():
    bs = _byte_size(min=1, max=10, short_unit_base=1024)
    assert isinstance(bs, click.ParamType)
    assert bs.name == "byte size"
    assert bs.min == 1
    assert bs.max == 10
    assert bs.short_unit_base == 1024
    assert bs.to_info_dict() == {
        "param_type": "ByteSize",
        "name": "byte size",
        "min": 1,
        "max": 10,
        "short_unit_base": 1024,
    }
    assert _byte_size().to_info_dict() == {
        "param_type": "ByteSize",
        "name": "byte size",
        "min": None,
        "max": None,
        "short_unit_base": 1000,
    }


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", 0),
        ("512", 512),
        ("512B", 512),
        ("512b", 512),
        ("10KB", 10_000),
        ("10kb", 10_000),
        ("10Kb", 10_000),
        ("1.5KB", 1500),
        ("1MB", 1_000_000),
        ("1.1MB", 1_100_000),
        ("2GB", 2_000_000_000),
        ("1TB", 10**12),
        ("1PB", 10**15),
        ("1KiB", 1024),
        ("1kib", 1024),
        ("1.5KiB", 1536),
        ("1MiB", 1024**2),
        ("1.5GiB", 3 * 1024**3 // 2),
        ("1TiB", 1024**4),
        ("1PiB", 1024**5),
        ("1K", 1000),
        ("1k", 1000),
        ("2M", 2_000_000),
        ("1G", 10**9),
        ("1T", 10**12),
        ("1p", 10**15),
        (".5K", 500),
        ("5.", 5),
        ("1.000KB", 1000),
        ("0.0B", 0),
    ],
)
def test_valid_conversions_default_base(value, expected):
    result = _byte_size().convert(value, None, None)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1K", 1024),
        ("1k", 1024),
        ("1.5k", 1536),
        ("1M", 1024**2),
        ("1G", 1024**3),
        ("1T", 1024**4),
        ("1P", 1024**5),
        # Explicit units are unaffected by short_unit_base.
        ("1KB", 1000),
        ("1KiB", 1024),
        ("3", 3),
    ],
)
def test_short_unit_base_1024(value, expected):
    result = _byte_size(short_unit_base=1024).convert(value, None, None)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("  10MB  ", 10_000_000),
        ("10 MB", 10_000_000),
        ("10\tKiB", 10_240),
        ("\n7\n", 7),
        ("1.5 GiB", 3 * 1024**3 // 2),
    ],
)
def test_whitespace_is_allowed(value, expected):
    assert _byte_size().convert(value, None, None) == expected


def test_exact_arithmetic_for_large_numbers():
    bs = _byte_size()
    value = "123456789012345678901234567890.5KB"
    assert bs.convert(value, None, None) == 123456789012345678901234567890500
    assert bs.convert("98765432109876543210987654321PiB", None, None) == (
        98765432109876543210987654321 * 1024**5
    )
    assert bs.convert("0.000001MB", None, None) == 1


@pytest.mark.parametrize(
    ("kwargs", "value"),
    [
        ({}, "0.5B"),
        ({}, "1.0001KB"),
        ({}, "0.0001K"),
        ({}, ".1"),
        ({"short_unit_base": 1024}, "0.1K"),
        ({}, "0.1KiB"),
        ({}, "123456789012345678901234567890.0001KB"),
        # Whole-number check comes before the bounds check.
        ({"min": 1}, "0.5B"),
    ],
)
def test_not_whole_number_of_bytes(kwargs, value):
    message = _error_message(_byte_size(**kwargs), value)
    assert message == f"{value!r} is not a whole number of bytes."


@pytest.mark.parametrize(
    "value",
    [
        "-1KB",
        "+1",
        "10XB",
        "",
        "   ",
        ".",
        "1e3",
        "1E3",
        "1_000",
        "1..5",
        "1.5.",
        "1 0MB",
        "1EB",
        "10 M B",
        "KB",
        "10KBB",
        "1 KiB extra",
        " 10XB ",
    ],
)
def test_invalid_strings(value):
    # Bounds must not mask the invalid message.
    message = _error_message(_byte_size(min=0, max=10), value)
    assert message == f"{value!r} is not a valid byte size."


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, "True is not a valid byte size."),
        (False, "False is not a valid byte size."),
        (1.0, "1.0 is not a valid byte size."),
        (1024.5, "1024.5 is not a valid byte size."),
        (b"1KB", "b'1KB' is not a valid byte size."),
        ([1], "[1] is not a valid byte size."),
    ],
)
def test_non_string_non_int_rejected(value, expected):
    assert _error_message(_byte_size(), value) == expected


def test_int_passthrough():
    bs = _byte_size()
    assert bs.convert(0, None, None) == 0
    assert bs.convert(12345, None, None) == 12345
    big = 10**30
    assert bs.convert(big, None, None) is big


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1KiB", 1024),
        ("2KiB", 2048),
        ("2KB", 2000),
        ("1024", 1024),
        (1024, 1024),
        (2048, 2048),
        (1500, 1500),
    ],
)
def test_bounds_inclusive_accepts(value, expected):
    assert _byte_size(min=1024, max=2048).convert(value, None, None) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1023", "'1023' is smaller than the minimum of 1024 bytes."),
        ("1KB", "'1KB' is smaller than the minimum of 1024 bytes."),
        (" 1023B ", "' 1023B ' is smaller than the minimum of 1024 bytes."),
        (1023, "1023 is smaller than the minimum of 1024 bytes."),
        ("2049B", "'2049B' is larger than the maximum of 2048 bytes."),
        ("3KB", "'3KB' is larger than the maximum of 2048 bytes."),
        (2049, "2049 is larger than the maximum of 2048 bytes."),
    ],
)
def test_bounds_violations(value, expected):
    assert _error_message(_byte_size(min=1024, max=2048), value) == expected


def test_single_sided_bounds():
    only_min = _byte_size(min=10)
    assert only_min.convert(str(10**20), None, None) == 10**20
    assert _error_message(only_min, "9") == (
        "'9' is smaller than the minimum of 10 bytes."
    )

    only_max = _byte_size(max=10)
    assert only_max.convert("0", None, None) == 0
    assert _error_message(only_max, "11") == (
        "'11' is larger than the maximum of 10 bytes."
    )

    equal = _byte_size(min=5, max=5)
    assert equal.convert("5B", None, None) == 5


@pytest.mark.parametrize(
    "kwargs",
    [
        {"short_unit_base": 1023},
        {"short_unit_base": 0},
        {"short_unit_base": 1},
        {"short_unit_base": 1000000},
        {"min": -1},
        {"max": -1},
        {"min": 10, "max": 9},
        {"min": 1025, "max": 1024, "short_unit_base": 1024},
    ],
)
def test_constructor_validation(kwargs):
    with pytest.raises(ValueError):
        click.ByteSize(**kwargs)


def test_constructor_accepts_valid_arguments():
    assert click.ByteSize(short_unit_base=1024).short_unit_base == 1024
    assert click.ByteSize(short_unit_base=1000).short_unit_base == 1000
    bs = click.ByteSize(min=0, max=0)
    assert bs.convert("0KB", None, None) == 0


def test_cli_string_default_and_value(runner):
    @click.command()
    @click.option("--cache", type=click.ByteSize(max=10**9), default="64MB")
    def cli(cache):
        click.echo(f"{type(cache).__name__}:{cache}")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "int:64000000\n"

    result = runner.invoke(cli, ["--cache", "1.5GB"])
    assert result.exit_code == 2
    assert (
        "Invalid value for '--cache': '1.5GB' is larger than the maximum of"
        " 1000000000 bytes." in result.output
    )

    result = runner.invoke(cli, ["--cache", "512MiB"])
    assert result.exit_code == 0, result.output
    assert result.output == f"int:{512 * 1024**2}\n"


def test_cli_int_default(runner):
    @click.command()
    @click.option("--buf", type=click.ByteSize(), default=4096)
    def cli(buf):
        click.echo(repr(buf))

    result = runner.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "4096\n"


@pytest.mark.parametrize(
    ("arg", "message"),
    [
        ("10XB", "'10XB' is not a valid byte size."),
        ("0.5B", "'0.5B' is not a whole number of bytes."),
        ("-1KB", "'-1KB' is not a valid byte size."),
    ],
)
def test_cli_invalid_value_usage_error(runner, arg, message):
    @click.command()
    @click.option("--cache", type=click.ByteSize())
    def cli(cache):
        click.echo(cache)

    result = runner.invoke(cli, ["--cache", arg])
    assert result.exit_code == 2
    assert f"Invalid value for '--cache': {message}" in result.output


def test_help_metavar(runner):
    @click.command()
    @click.option("--cache", type=click.ByteSize(), help="Cache size.")
    @click.argument("limit", type=click.ByteSize())
    def cli(cache, limit):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "--cache SIZE" in result.output
    assert "[OPTIONS] SIZE" in result.output
