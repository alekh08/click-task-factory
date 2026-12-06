# Add a `ByteSize` parameter type for human-readable sizes

**Motivation**

CLIs often accept sizes such as cache sizes, upload limits or buffer sizes. Today each project writes its own parser for values like `10MB` or `1.5GiB`, along with its own error messages, and those parsers often get rounding and unit handling wrong. Click should provide a built-in parameter type that turns these strings into an exact integer number of bytes, with optional bounds and the standard Click error reporting.

## Requirements

**Public API**

- Add `click.ByteSize(min: int | None = None, max: int | None = None, short_unit_base: int = 1000)`.
- It must be importable from both `click` and `click.types`.
- It subclasses `click.ParamType` (`ParamType[int]`). Converted values are Python `int`.

**Attributes and metadata**

- `name == "byte size"`.
- The instance attributes `min`, `max` and `short_unit_base` store the constructor arguments unchanged.
- `get_metavar(param, ctx)` returns `"SIZE"` for both options and arguments.
  - An option `--cache` shows `--cache SIZE` in `--help`.
  - An argument with this type shows as `SIZE` in the usage line, e.g. `[OPTIONS] SIZE`.
- `to_info_dict()` returns:
  `{"param_type": "ByteSize", "name": "byte size", "min": <min>, "max": <max>, "short_unit_base": <base>}`

**Constructor validation**

Each of these raises `ValueError`:

| Condition | Message |
|---|---|
| `short_unit_base` is not exactly the int `1000` or `1024` | `'short_unit_base' must be 1000 or 1024.` |
| `min` is not `None` and is negative | `'min' must not be negative.` |
| `max` is not `None` and is negative | `'max' must not be negative.` |
| both bounds are set and `min > max` | `'min' must not be greater than 'max'.` |

`min == max` is allowed.

**`convert(value, param, ctx)`**

`param` and `ctx` may be `None`. Every failure goes through `ParamType.fail`, so it raises `click.BadParameter`. The exception's `.message` is exactly one of the messages below. `{value!r}` is always the original input value, exactly as passed and not stripped.

1. **Non-bool `int`.** The value is not parsed. It goes through the bounds check and is returned unchanged, as the same object.
2. **`str`.**
   - Strip leading and trailing whitespace.
   - The stripped string must fully match `<number><optional ASCII whitespace><optional unit>`.
   - `<number>` uses only ASCII digits and at most one `.`, and has at least one digit. Valid examples: `10`, `1.5`, `.5`, `5.`.
   - Invalid numbers: signs, exponents (`1e3`, `1E3`), underscores, spaces inside the number, a lone `.`, and multiple dots.
   - Units are ASCII letters, matched case-insensitively:
     - `B` or no unit means ×1.
     - `KB`, `MB`, `GB`, `TB`, `PB` mean 1000¹ to 1000⁵.
     - `KIB`, `MIB`, `GIB`, `TIB`, `PIB` mean 1024¹ to 1024⁵.
     - `K`, `M`, `G`, `T`, `P` mean `short_unit_base`¹ to `short_unit_base`⁵.
     - `short_unit_base` never affects `KB`-style or `KiB`-style units.
   - Any other unit is invalid, e.g. `EB`, `XB`, `KBB`, `M B`, or trailing text.
   - Arithmetic is exact. Use integers or decimals, never floats or limited-precision contexts, and support arbitrarily many digits.
   - If number × multiplier is not a whole number of bytes, fail with `{value!r} is not a whole number of bytes.`
   - Otherwise return the `int`.
   - Any non-matching string, including `''` and whitespace-only strings, fails with `{value!r} is not a valid byte size.`
3. **Any other type**, including `bool`, `float`, `bytes` and `list`, fails with `{value!r} is not a valid byte size.` For example, `True is not a valid byte size.` or `1.0 is not a valid byte size.`

**Order of checks**

1. Validity.
2. Whole-number check.
3. Minimum bound.
4. Maximum bound.

Bounds never mask the validity or whole-number errors. For example, `'0.5B'` with `min=1` reports the whole-number error.

**Bounds**

- Bounds are inclusive and expressed in bytes.
- They are compared against the converted byte count.
- `None` means unbounded on that side.
- If the result is below `min`: `{value!r} is smaller than the minimum of {min} bytes.`
- If the result is above `max`: `{value!r} is larger than the maximum of {max} bytes.`

**Command-line integration**

- String defaults are converted like command-line values.
- Int defaults pass through unchanged after the bounds check.
- Errors appear as the standard usage error with exit code 2, e.g. `Invalid value for '--cache': '10XB' is not a valid byte size.`

## Examples

```python
bs = click.ByteSize()
bs.convert("1.5KiB", None, None)    # 1536
bs.convert("1.1MB", None, None)     # 1100000
bs.convert("  10 MB ", None, None)  # 10000000
bs.convert(".5K", None, None)       # 500
bs.convert("0.000001MB", None, None)  # 1
click.ByteSize(short_unit_base=1024).convert("1.5k", None, None)  # 1536
click.ByteSize(short_unit_base=1024).convert("1KB", None, None)   # 1000
bs.convert("0.5B", None, None)      # BadParameter: '0.5B' is not a whole number of bytes.
click.ByteSize(min=1024).convert(1023, None, None)
# BadParameter: 1023 is smaller than the minimum of 1024 bytes.
```

```python
@click.command()
@click.option("--cache", type=click.ByteSize(max=10**9), default="64MB")
def cli(cache):
    click.echo(f"{type(cache).__name__}:{cache}")
```

```
$ cli
int:64000000
$ cli --cache 1.5GB
Error: Invalid value for '--cache': '1.5GB' is larger than the maximum of 1000000000 bytes.
```

The second invocation exits with code 2.

## Notes

- Keep all existing behaviour backward compatible. Existing parameter types must not change.
- Use only Click's public API.
- Make changes under `src/click/`, mainly `types.py`, plus the export in `__init__.py`.
- Tests are provided separately. Do not rely on adding them.
