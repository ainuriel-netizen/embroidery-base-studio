# Embroidery Base Studio

**Python desktop prototype · v0.5.5 · Work in progress**

Embroidery Base Studio is an experimental desktop tool for converting supported OXS cross-stitch patterns into editable, perforated embroidery bases. It generates contours, candidate internal cutouts and puncture holes from stitch coordinates, with visualization and fabrication-oriented export.

> **Experimental prototype:** digital geometry does not guarantee physical durability or production readiness. Verify materials, hole sizes, bridges and cutting tolerances independently.

## Capabilities

- Import supported OXS / OXS.XML patterns.
- Generate outer contours, candidate internal cutouts and stitch-based puncture holes.
- Edit cutouts and holes; adjust positions, diameter, and some geometry parameters.
- Preview embroidery and base geometry; manually review backstitch and French-knot adaptations.
- Save editable `.ebs` projects.
- Export SVG, DXF, PNG previews and reports; optional STL output (may be slow).
- Run automated tests and experimental calibration tools.

### Version 0.5.5

Includes heuristic backstitch adaptation suggestions such as merging selected collinear segments and relocating fractional endpoints. Proposals require visual inspection. See [release notes](RELEASE_0.5.5.md).

## Screenshots

The screenshots use an **original synthetic demonstration pattern**, not a third-party embroidery chart.

![Editor](docs/images/editor.png)

![Stitch visualization](docs/images/stitch_view.png)

## Windows quick start

1. Install Python 3.13.
2. Clone or download the repository.
3. Run `Start_Windows.bat` to set up dependencies and launch the application.
4. Open `examples/original_compass_demo.oxs` to try the included original pattern.

Alternatively: `pip install -r requirements.txt`, then `python app.py`.

Dependencies include Tkinter, Shapely, NumPy, SciPy, Matplotlib, ezdxf, trimesh and Pillow.

## Original demonstration patterns

The `examples/original_patterns/` folder contains four original patterns:

| Design | Purpose |
| --- | --- |
| Original Compass | Symmetric geometric motif |
| Frost Lace | Snowflake and narrow material regions |
| Botanical Heart | Organic outline and small floral elements |
| Garden Rosette | Radial floral geometry |

Each design has an OXS file and cross-stitch chart. Colors are illustrative and do not correspond to assigned DMC floss numbers. The project does not distribute commercial or third-party embroidery patterns.

## Tests and limitations

Run `Run_Tests.bat` on Windows or `python run_tests.py` in a suitable graphical environment. The v0.5.5 release report records 48 automated Linux/Xvfb checks; this is not exhaustive Windows or manufacturing validation.

Some OXS constructs remain unsupported; manual review is required for decorations, knots and backstitch adaptations. STL generation on large designs may be computationally intensive.

## Project organization

- `app.py`, `legacy_ui.py` — desktop interface
- `core.py` — parsing, geometry and export
- `visualization*.py` — previews
- `backstitch_adaptation.py`, `knot_adaptation.py` — adaptation proposals
- `production.py`, `calibration.py` — experimental fabrication utilities
- `run_tests.py`, `test_suite.py`, `test_*.py` — tests
- `examples/` — original demo patterns
- `docs/images/` — screenshots

## Development notes

This is an independently directed **AI-assisted software development project**, developed through iterative prototypes, regression checks and validation of generated geometry. It is not represented as a finished commercial tool.

**Status:** active development, version 0.5.5.
