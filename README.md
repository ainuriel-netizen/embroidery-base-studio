# Embroidery Base Studio

**Python desktop prototype · v0.5.5 · Work in progress**

Embroidery Base Studio is an experimental desktop tool that converts supported OXS cross-stitch patterns into editable, perforated bases for embroidery, with previews and fabrication-oriented exports. It explores a practical problem: placing puncture holes only where the stitches require them while generating an outer contour and optional internal cutouts.

> **Prototype, not production-ready.** Geometry, material strength, cutting kerf, stitch placement, and machine-specific tolerances must be checked independently before physical fabrication. The app has not been validated through physical production testing.

## Screenshots

The screenshots below use an **original procedurally generated demonstration pattern** included in this repository, not a commercial embroidery design.

![Desktop editor with the generated perforated base](docs/images/editor.png)

<details>
<summary>Stitch-layer view</summary>

![Stitch-layer display](docs/images/stitch_view.png)

</details>

## What it does

- Imports supported **OXS / OXS.XML** stitch patterns and interprets stitch coordinates and palette data.
- Generates perforated base geometry, outer contours, and candidate internal cutouts.
- Offers interactive editing of cutouts and holes, including add/remove/move/diameter adjustments and limited undo/redo.
- Supports technique selection, half-stitch direction controls, and manual review of French-knot and backstitch adaptations.
- Saves editable **`.ebs` projects** containing the original imported XML and project settings; treat these files as private when source patterns are licensed.
- Exports SVG, DXF, preview PNG, and a report; STL generation is optional and may be slow for complex designs.
- Provides calibration and fabrication-related tools for experimental workflows.

### What's new in v0.5.5

Backstitch adaptation can propose merging certain collinear segments and relocating fractional endpoints toward appropriate grid points. The original source pattern is preserved. All proposals require review; the method is heuristic and not guaranteed to produce an aesthetically correct result.

See [Release notes](RELEASE_0.5.5.md) and [Changelog](CHANGELOG.md) for details.

## Run locally (Windows)

1. Install **Python 3.13**.
2. Download or clone this repository.
3. Double-click `Start_Windows.bat`. It creates a virtual environment and installs the dependencies on first run.
4. Select **Open OXS**, then choose `examples/original_compass_demo.oxs` to explore the editor without any third-party pattern files.

Alternatively, after installing dependencies from `requirements.txt`, run `python app.py`.

**Dependencies:** Python, Tkinter, Shapely, NumPy, SciPy, Matplotlib, ezdxf, trimesh, Pillow. Tkinter availability depends on the system Python distribution.

## Original demonstration patterns

Four original embroidery designs are available under [`examples/original_patterns/`](examples/original_patterns):

| Pattern | Purpose | Chart |
| --- | --- | --- |
| Original Compass | Symmetric geometric test motif | [Chart](examples/original_patterns/Original_Compass/Stitch_Chart.png) |
| Frost Lace | Branching snowflake and narrow material regions | [Chart](examples/original_patterns/Frost_Lace/Stitch_Chart.png) |
| Botanical Heart | Organic shape with floral detailing | [Chart](examples/original_patterns/Botanical_Heart/Stitch_Chart.png) |
| Garden Rosette | Radial floral geometry | [Chart](examples/original_patterns/Garden_Rosette/Stitch_Chart.png) |

The patterns contain full crosses and approximate palette colors; they are intended for experimentation and stitching. No floss-number matching is provided. The supplied cross-stitch charts are distinct from physical manufacturing instructions. Each OXS file can be opened directly in EBS. No third-party embroidery charts are included.

## Test and validation

Run `Run_Tests.bat` on Windows, or `python run_tests.py` in an appropriate desktop environment. GUI tests require a graphical display; on Linux, a virtual display such as Xvfb can be used.

The supplied v0.5.5 release notes report **48 automated checks passing under Linux/Xvfb**. This does **not** constitute Windows compatibility certification, exhaustive regression testing on all OXS types, or physical manufacturing validation.

## Structure

| File / folder | Purpose |
| --- | --- |
| `app.py`, `legacy_ui.py` | Desktop editor and interface |
| `core.py` | Parsing, geometry generation and export |
| `backstitch_adaptation.py`, `knot_adaptation.py` | Stitch adaptation proposals |
| `visualization.py`, `visualization_ui.py` | Visual previews |
| `production.py`, `calibration.py` | Experimental fabrication and calibration workflows |
| `run_tests.py`, `test_suite.py` and `test_*.py` | Automated checks |
| `configs/` | Example configuration files |
| `examples/` | Original synthetic demo pattern, generator and additional original charts |
| `docs/images/` | Screenshots using the demo pattern |

## Known limitations

- Some OXS constructs are unsupported or need manual interpretation.
- Backstitch, knot and decorative-element adaptations require visual inspection.
- Complex full-size STL generation can be computationally expensive.
- Not all combinations of editing operations or Windows installations have been tested.
- A digital preview does not establish material durability, cut quality or safe manufacturability.

## Development approach

This is an independently directed, **AI-assisted development project**. AI tools have been used in implementing and iterating on code; the application is exercised through targeted tests, regression checks, and review of generated geometry. This repository documents an evolving prototype rather than presenting it as a finished commercial product.

## Rights and sample data

The repository includes an original generated demo. **Third-party embroidery charts, OXS files, and instructions are deliberately excluded.** Users are responsible for respecting the terms of any patterns they import. No license is granted for redistribution of third-party content.

## Project status

Active prototype development, **v0.5.5**. Issues, validation and feature work remain open.
