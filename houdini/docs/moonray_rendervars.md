# MoonRay RenderVars

Create **MoonRay RenderVars** in Solaris, enable the AOVs you need, and select
`/Render/Vars/*` in a standard Render Product LOP. Assign that product in Render
Settings and use MoonRay in the standard USD Render ROP. The HDA only authors
RenderVars. Its optional **Set Up AOV Preview** button creates a separate branch
of standard Render Product, Render Settings and Configure Layer LOPs; it creates
no output destination or ROP. Repeated clicks reuse the generated branch.

## Solaris viewport setup

The normal shaded Houdini viewport does not display MoonRay AOVs. Enabling a
RenderVar also does not assign it to a render product. Use this standard LOP
chain for interactive preview:

`scene → MoonRay RenderVars → Render Product → Render Settings`

For automatic setup, enable your AOVs and click **Set Up AOV Preview**. The button
assigns a live list of authored RenderVars with enabled beauty first, activates
the settings with Configure Layer, displays that final node, and selects the
production MoonRay delegate in open Solaris Scene Viewers when available.
The steps below describe the equivalent manual setup.

1. Enable Beauty and the desired AOVs on MoonRay RenderVars.
2. On the standard Render Product, use product type **raster** and set
   **Ordered Render Vars** to `/Render/Vars/beauty /Render/Vars/*` for beauty-first
   ordering when Beauty is enabled (adapt this if the root changed). With Beauty
   disabled, use only `/Render/Vars/*`.
3. On the standard Render Settings, assign that product and make those settings
   active for the viewport. Display the final node in the chain.
4. Open the viewport's **Persp** menu and select the production **MoonRay**
   delegate. Open **Render Outputs** on the right toolbar to select an AOV.

If the output menu contains only `color`, check the selected delegate, active
settings, and product's `orderedVars` relationship. A sphere connected directly
to MoonRay RenderVars does not establish the product/settings relationships.
Restart Houdini after updating the renderer plugin so its AOV support declaration
is reloaded. GUI preview discovery remains a separate acceptance check from the
validated husk buffer/readback path.

References: [Solaris scene viewer](https://www.sidefx.com/docs/houdini/solaris/view.html),
[AOV viewing and ordering](https://www.sidefx.com/docs/houdini/solaris/support/aovs.html),
[SideFX viewport product/var ordering explanation](https://www.sidefx.com/forum/post/429884/).

Built-in outputs have independent enable, MoonRay math filter, and precision
controls. Custom entries support primitive attributes, material expressions,
LPEs, visibility expressions, and Extra AOV LPE user events. Output names must
be valid USD identifiers and unique among enabled entries. Sources/expressions
are required. All built-ins start disabled; custom entries start enabled when
added. Source expressions and output channel names are independent.

The setup button orders enabled beauty first, then the remaining authored
RenderVars by path. The menu labels beauty as `color` because that is its required
Hydra source name. It does not enable beauty automatically. Existing products
created with the older wildcard setup need one more click on **Set Up AOV
Preview** after reloading the updated HDA. The button creates a separate branch;
it does not replace an existing downstream rendering network. Re-running it
resets assignment and activation on that generated branch. Camera and resolution
overrides on its settings are disabled so the interactive view supplies them.

Beauty always uses `sourceName=color`, `dataType=color4f`, and
`driver:parameters:aov:format=color4f`, matching PR #228's RGBA contract.
Other AOVs retain float Hydra data types, with half/float image precision
specified independently in both MoonRay channel settings and Houdini's driver
format metadata. Half precision is available for tested RGB/XYZ buffers. Scalar,
UV and wireframe presets are fixed to float because unrestricted half readback
corrupts their values in this runtime. Custom scalar/UV requests for half raise
a clear node error instead of producing an invalid image. Denoise albedo is `D.albedo` tagged `as albedo`; denoise normal
is state variable N tagged `as normal`, with RGB suffixes.

Native result and state-variable mappings are authored explicitly using
`parameters:moonray:*`. This avoids relying on preset-name inference in the
current delegate. Denoise normal and custom entries use unique source aliases
because the delegate keys internal outputs by sourceName. Their actual
attribute/expression is supplied through the existing MoonRay overrides.

## Preset mapping

All presets start disabled. Beauty has fixed float RGBA precision; other presets
default to float. Math filters default to average, except Hydra depth (minimum).
Outputs marked experimental retain the limitations listed below.

| Preset | USD data type | MoonRay result / expression |
| --- | --- | --- |
| `beauty` | `color4f` | beauty (sourceName=color) |
| `alpha` | `float` | alpha |
| `depth` | `float` | depth |
| `Z` | `float` | state variable / depth |
| `N` | `normal3f` | state variable / N |
| `Ng` | `normal3f` | state variable / Ng |
| `P` | `point3f` | state variable / P |
| `Wp` | `point3f` | state variable / Wp |
| `St` | `float2` | state variable / St |
| `dPds` | `float3` | state variable / dPds |
| `dPdt` | `float3` | state variable / dPdt |
| `dSdx` | `float` | state variable / dSdx |
| `dSdy` | `float` | state variable / dSdy |
| `dTdx` | `float` | state variable / dTdx |
| `dTdy` | `float` | state variable / dTdy |
| `motionvec` | `float2` | state variable / motionvec |
| `denoise_albedo` | `color3f` | material aov / D.albedo |
| `material_albedo` | `color3f` | material aov / albedo |
| `material_emission` | `color3f` | material aov / emission |
| `material_normal` | `normal3f` | material aov / normal |
| `material_roughness` | `float2` | material aov / roughness |
| `material_pbr_validity` | `color3f` | material aov / pbr_validity |
| `material_color` | `color3f` | material aov / color |
| `material_matte` | `float` | material aov / matte |
| `material_radius` | `color3f` | material aov / radius |
| `material_factor` | `float` | material aov / fresnel.factor |
| `denoise_normal` | `normal3f` | state variable / N |
| `weight` | `float` | weight |
| `heatmap` | `float` | time per pixel |
| `wireframe` | `color3f` | wireframe |
| `beauty_aux` | `color3f` | beauty aux |
| `alpha_aux` | `float` | alpha aux |
| `cryptomatte` | `float` | cryptomatte |

The generator is the canonical preset definition. Custom families author native
`primitive_attribute`, `material_aov`, `lpe` or `visibility_aov` expressions.
Extra AOV entries use LPE user events rather than DisplayFilter graphs.

## Prerequisites and limitations

- Motion vectors require motion blur and animated transforms or geometry.
- Primitive attributes must be present on the rendered geometry.
- Extra AOV expressions use MoonRay user events, for example `C'U:my_aov'`.
- `Z` is camera-distance depth; `depth` follows Hydra's depth-buffer mapping.
- Cryptomatte requires Render Settings attribute
  `moonray:sceneVariable:deep_id_attribute_names` (string array with one ID
  attribute). Without it the current renderer can assert. Merely adding a
  geometry primvar does not configure the scene's deep-ID channels.
- The current Hydra buffer path does **not** return usable Cryptomatte coverage
  layers or metadata. Its toggle is in **Additional Outputs (Experimental)**,
  together with adaptive auxiliary buffers and material radius/factor presets.
  These are not production-validated outputs. Auxiliary-only fixtures crash
  in the existing renderer; these controls remain off by default.
- DisplayFilter object references are not supported by the delegate's
  `ValueConverter`; this asset does not expose a nonfunctional reference input.

## Rebuild and validation

### Experimental outputs and promotion criteria

`cryptomatte`, `beauty_aux`, `alpha_aux`, `material_radius` and `material_factor`
are explicitly experimental and disabled by default. UI exposure is not a
support claim. Use isolated test scenes for these outputs; auxiliary-only
rendering currently crashes in the tested renderer.

| Output | Current blocker | Required before promotion |
| --- | --- | --- |
| Cryptomatte | Zero scalar output; missing usable coverage layers and manifest. | Correct production Hydra buffer transport, scene-dependent IDs/coverage and standard Cryptomatte metadata; successful extraction in a compatible compositor. |
| Beauty/alpha auxiliary | Zero combined output and auxiliary-only crashes. | Configure a scene that generates the native adaptive buffers; fix any transport/lifecycle defects; nonzero correct readback in individual and combined renders with clean exits. |
| Material radius | No subsurface proof scene. | A supported subsurface material with known nonzero radius and matching scene-dependent individual/combined output. |
| Material factor | The clean-build fixture returns finite nonzero values, but has no known reference result for the expression. | A material/expression fixture with known values and float/available half readback within appropriate tolerance. |

Every promotion also requires production `HdMoonrayRendererPlugin` checks in
Solaris and husk, correct channels/components, numerical readback without packing
corruption, and toggle/recook/save/reopen checks. Existing shutdown aborts must
not be counted as clean passes. Documented experimental status allows review of
these controls; it does not make the full implementation production-stable.

Run `scripts/build_moonray_rendervars.py` using the target Houdini's `hython`.
The generated HDA embeds its PythonModule and has no external Python module or
Arnold dependency. The normal DCC CMake install includes the HDA and generator.

Run `houdini/tests/validate_moonray_rendervars.py` with hython to test presets,
toggles, custom entries, paths, errors and HIP save/reopen, and generate fixtures.
Run `houdini/tests/validate_moonray_preview.py` with hython to check standard
product/settings relationships, beauty-first ordering, root/toggle recooks,
repeated setup clicks and save/reopen. This test does not launch a GUI renderer.
Then run `houdini/tests/render_moonray_rendervars.py` with Python/OpenImageIO
and `houdini/tests/read_moonray_rendervars.py` with hython for Copernicus readback.
Set `MOONRAY_RENDERVARS_TEST_DIR` and `MOONRAY_TEST_HUSK` for another machine.
Inspect `render_report.json`: nonzero pixels and correct channels matter, not
just a zero exit status. Material radius can legitimately be zero without
subsurface scattering; emission and motion similarly depend on the scene.

The delegate needs `aovsupport=true` in UsdRenderers.json. Clients supplying
AOV bindings, including husk, must use its existing render-buffer route even
when an active RenderSettings prim exists. The former direct-to-disk route left
husk's buffers empty and husk overwrote the output with zero-filled channels.
The accompanying small render-pass fix selects buffer rendering and applies
active batch settings, including the required deep-ID configuration. Clients
without buffer bindings retain direct product rendering.

The same compatibility patch converts USD asset paths to any MoonRay string
attribute, preferring the resolved path and falling back to the authored path.
It translates token or string ramp interpolation values to MoonRay's integer
vector representation, including Houdini's `hermite`, `smoothstep`, `bezier`
and B-spline spellings. A default `AttributeMap` request named `P` or `N` is
mapped to MoonRay's built-in position or shading-normal mode. An explicitly
authored `map_type` remains authoritative. Invalid shader connections remain
diagnostic; the delegate does not synthesize unsupported shader inputs.

Display-style refinement now drives MoonRay `mesh_resolution` only for
subdivision surfaces. Polygon meshes use resolution 1 unless the artist authors
`moonray:mesh_resolution`. This keeps a high viewport refine level from causing
unbounded displacement tessellation on an already dense polygon mesh while
preserving explicit overrides.

On macOS, MaterialX shader DSOs use `@loader_path` install RPATHs so nodes such
as `ND_texcoord_vector2` and `ND_image_vector3` can load the implementation
library from the sibling `lib` directory. ELF `$ORIGIN` is retained on other
platforms.

Renderer-side Arras `stopped`/`stopping` status is terminal for the current
frame. The delegate clears the active update, records the stop reason, and lets
Hydra convergence finish instead of leaving husk at low CPU indefinitely.
Connection retry exhaustion follows the same rule. This does not yet make husk
return a nonzero status: Houdini 22.0.440 can still exit zero and write a small
empty EXR after an MCRT failure, so logs and pixel data remain authoritative.

The clean-build commands used for this evidence were:

```sh
cmake --build /Applications/MoonRay/build --target \
  hydramoonray hd_moonray hd_moonray_debug \
  hdmoonray_compatibility_test hdmoonray_renderpass_convergence_test \
  hdmoonray_primvar_sampling_test -j8

env \
  DYLD_LIBRARY_PATH=/Applications/MoonRay/build/moonray/hydra/hdMoonray/lib/hydramoonray:/Applications/Houdini/Houdini22.0.440/Frameworks/Python.framework/Versions/3.13:/Applications/Houdini/Houdini22.0.440/Frameworks/Houdini.framework/Versions/Current/Libraries:/Applications/MoonRay/installs/openmoonray/lib:/Applications/MoonRay/installs/lib \
  RDL2_DSO_PATH=/Applications/MoonRay/installs/openmoonray/rdl2dso.proxy:/Applications/MoonRay/installs/openmoonray/rdl2dso \
  ctest --test-dir /Applications/MoonRay/build/moonray/hydra/hdMoonray/tests \
    --output-on-failure \
    -R '^hdmoonray_(compatibility|renderpass_convergence|primvar_sampling)$'

source /Applications/MoonRay/installs/openmoonray/scripts/macOS/setupHoudini.sh
/Applications/Houdini/Houdini22.0.440/Frameworks/Houdini.framework/Versions/Current/Resources/bin/husk \
  -R HdMoonrayRendererPlugin --headlight none --no-mplay \
  --make-output-path --fast-exit 1 --settings /Render/Settings -f 1 \
  /Applications/MoonRay/runtime-fixtures/moonray_rendervars/combined.usda
oiiotool --info -v -a \
  /Applications/MoonRay/runtime-fixtures/moonray_rendervars/combined.exr
```

References:
- https://github.com/OpenMoonRay/openmoonray/pull/228
- https://docs.openmoonray.org/user-reference/how-to-guides/render-outputs/
- https://docs.openmoonray.org/user-reference/scene-objects/render-output/RenderOutput/

## Current evidence (Houdini 22.0.440 / Hydra scene-index path)

The H20.5 pinned references below are historical baselines and process guidance,
not claims that their backend/node implementation was copied into H22.

| Area | Classification | Current evidence |
| --- | --- | --- |
| HDA authoring | PROVEN | Every preset toggles on/off, custom entries validate, root changes work, HIP save/reopen preserves 38 enabled variables. |
| Production buffer transport | PROVEN | Native/material/denoise, derivatives, motion, diagnostics, LPE, visibility, primitive attribute, and Extra AOV outputs contain scene-dependent data in a combined 38-part EXR. |
| Data values | PROVEN | Custom float attribute max is exactly 0.375; normals and denoise normals match; emission retains the authored linear values 0.1/0.02/0.01 to float tolerance. |
| Image precision | PROVEN / constrained | RGB/XYZ half formats are checked against float values. Scalar/UV/wireframe remain float after corrupt unrestricted-half readback; beauty remains float RGBA. |
| Individual render completion | OBSERVED | 40 fixtures: 30 clean exits, 8 shutdown aborts after writing filled EXRs, 2 auxiliary-only crashes with no EXR. Do not classify aborts as clean render passes. |
| Cryptomatte | OBSERVED / unsupported | Zero scalar output, no coverage layers/manifest; not a usable Cryptomatte result. |
| Adaptive auxiliary outputs | OBSERVED / unsupported | Zero in the combined fixture; auxiliary-only fixtures crash. |
| Material radius / factor | EXPERIMENTAL | Radius is zero without a subsurface proof scene. Factor is finite and nonzero (fixture maximum 3.8276417), but lacks a known reference result. Neither is promoted. |
| C++ regression checks | PROVEN | Primvar sampling, terminal convergence, render routing, asset paths, ramp interpolation, and reserved P/N mapping pass (3/3). |
| Renderer failure termination | PROVEN / constrained | An MCRT crash returns control in about 22 seconds and reports the Arras stop reason. Houdini still returns zero and may write an empty EXR, so exit status alone is insufficient. |
| Saved production-scene regression | PROVEN output / shutdown constrained | Without scene edits, the 1,046,074-triangle displaced polygon mesh renders a finite 40x23 RGBA EXR. Generated RDL records `mesh_resolution=1`; the prior display-refine-derived value 256 caused the vector-length failure and MCRT crash. The known post-output `Pure virtual function called` shutdown abort remains. |
| Live Solaris AOV menu | OBSERVED | User confirmed preview setup works and supplied a screenshot with N, color and denoise outputs selectable. The subsequent beauty-first change is checked through product ordering; its final GUI menu order is not yet confirmed. |
| Live IPR pixel parity and color presentation | UNKNOWN | GUI discovery does not prove numerical parity, restart behavior or every render-space combination. |
| Copernicus readback | PROVEN | File COP reads all 38 layers; RGBA beauty/RGB N/UV St have correct components and custom float sample equals 0.375. |
| Native RDL mapping | PROVEN | combined.rdla records native result/state-variable/material/LPE/visibility/primvar overrides and denoiser tags. |

The final clean production run writes a finite RGBA beauty EXR and a 38-part
combined EXR with no NaNs. The combined run can still emit
`Pure virtual function called` after writing the filled file. That shutdown
abort is separate from terminal MCRT failure handling and remains unresolved.
Fixtures, generated RDL, logs and pixel statistics are retained under
`runtime-fixtures/moonray_rendervars`.

Pinned reference documents:
- https://github.com/gripeyes/hdMoonray/blob/deab18442404369697a2a21e034dd5fb27add96d/docs/hdMoonray_stable_vs_wip_matrix.md
- https://github.com/gripeyes/hdMoonray/blob/deab18442404369697a2a21e034dd5fb27add96d/docs/hdMoonray_aov_audit.md
- https://github.com/gripeyes/hdMoonray/blob/deab18442404369697a2a21e034dd5fb27add96d/docs/houdini20_5_usd_hydra_render_contract.md

### Half readback failure reproduction

`runtime-fixtures/moonray_rendervars/repro/half_unrestricted.py` reconstructs an
unrestricted-half fixture from the normal combined USD. Run it with hython,
then render `repro/combined_half_unrestricted.usda` using production husk and
inspect scalar/UV layers with OpenImageIO. The authored custom float value is
0.375; unrestricted half readback produced large unrelated values and NaNs in
several scalar/UV layers. This is separate from the historic ARM PackTiles fix,
which is already present in the current source. This task makes no claim about
the precise loss point of the new failure. The shipped node blocks the affected
precision choices rather than adding a new output transport system.
