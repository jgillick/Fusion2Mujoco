# Autodesk Fusion 360 to Mujoco export tool

An advanced Fusion 360 add-in that exports your model to a [MuJoCo](https://mujoco.org/) MJCF XML model file, complete with joints, appearance/colors, and optional collision geometry.

## Installation

Fusion2Mujoco is not yet available in the Fusion 360 Add-In store, so it must be installed manually.

1. **Download the add-in.** Clone this repository or download and extract the zip.

2. **Open Fusion 360** and go to **Utilities → Add-Ins** (or press `Shift+S`).
   <br /><img src="docs/images/install/add-ins-location.png" height="100" alt="" />

3. Click the **+** button and **Script or add-in from device**.
   <br /><img src="docs/images/install/add.png" height="100" alt="" />

4. Browse to the root repo folder (the one containing `Fusion2Mujoco.py`) and click **Open**.
   <br /><img src="docs/images/install/dir-selection.png" height="200" alt="" />

5. The add-in will appear in the list. Toggle the "Run on Startup" checkbox, and the "Run" switch.
   <br /><img src="docs/images/install/list.png" height="50" alt="" />

6. Optionally check **Run on Startup** so the add-in loads automatically every time Fusion 360 opens.

Once loaded, an **Export to Mujoco** button appears in the **Utilities** panel of the Design workspace toolbar.

## Usage

1. Open the Fusion 360 assembly you want to export. The model should use joints to connect all the components to one another, with one root component. Prefer standard joints, because as-built joints might not work in all cases.

2. Goto the **Utilities** tab and click the **Export to Mujoco** button in the toolbar
   <br /><img src="docs/images/toolbar.png" height="100" alt="" />

3. Configure the export options in the dialog (see [Export Options](#export-options) below), then click **OK**.

4. Choose where you want th export files to be saved

5. A progress dialog tracks the export. You can cancel at any time. The Text Commands panel will display detailed log output.

6. When the export completes, the output is written to the selected directory.

## Export Options

<img src="docs/images/options_general.png" width="200" alt="" />
<img src="docs/images/options_collisions.png" width="200" alt="" />

| Option                          | Description                                                                                                                                                                                                                                                                                                                                                    |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Name**                        | The name used for the output folder and the `model` attribute of the MJCF file. Cannot be blank or contain characters that are invalid in file names. The name is remembered per model.                                                                                                                                                                        |
| **Ground plane / Light**        | Adds a checkerboard ground plane and a directional light to the scene. The model root is automatically lifted so its lowest point sits exactly on the ground. Disable this when the model will be `<include>`d into a larger simulation environment.                                                                                                           |
| **Include colors**              | Reads the appearance (color, roughness, metalness) assigned to each component in Fusion 360 and writes `<material>` assets into the MJCF. Textures and image-based patterns are not exported.                                                                                                                                                                  |
| **Use short names**             | Shortens body and mesh names by dropping path segments that are identical across all instances, keeping only the segments needed to uniquely identify each body. Useful for deeply nested assemblies where the full path is unwieldy.                                                                                                                          |
| **Debug / Preview joint graph** | Builds the kinematic tree from the model's joints and opens a diagram of it in your browser, without exporting anything. This is useful for debugging when some bodies a floating "freejoint" bodies at export.                                                                                                                                                |
| **Collision meshes**            | Runs [CoACD](https://github.com/SarahWeiii/CoACD) on each visual mesh to produce a set of convex collision hulls. Enables accurate contact simulation but significantly increases export time (potentially several minutes per component). When enabled, visual geoms are placed in a non-colliding group and separate collision geoms are added to each body. |
| **Concavity threshold**         | Default CoACD threshold when **Per-component collision** is off, or as the default for rows that follow the global value. Valid range is 0.01 – 1.0.                                                                                                                                                                                                           |
| **Per-component collision**     | Checkbox on a group that reveals a table (one row per exportable component): enable collision meshes and set a threshold per component. When checked, those values are saved in the exported design and used for export. When unchecked, only the global **Collision meshes** / **Concavity threshold** apply.                                                      |

## Limitations

### A component can have bodies or other components, but not both

Due to how the exporter is build, if a component contains both bodies and other components, some of the joints might not be recognized.

### Each component can only be the child link of one joint

The MJCF format represents the kinematic structure as a tree, where each body has exactly one parent. If the same Fusion component appears as the child (Component 1) in more than one joint (standard or as-built), the export stops with an error naming the component and both joints. Structure your assembly so that each moving component is the child of exactly one joint.

Suppressed joints are ignored.

### Joints cannot form a loop

For the same reason, a set of components whose joints form a closed loop (A is the
parent of B, B of C, and C of A) cannot be represented: none of them has a path back
to the world, so none can be placed. The export stops with an error naming the
components in the loop.

Closed loops are common in linkages such as four-bar mechanisms. MuJoCo models these
with an `<equality>` constraint rather than a joint; break the loop in Fusion by
suppressing one joint, then add the constraint to the exported XML by hand.

### As-built joints might not work

There are some cases where as-built joints will not work. You should use standard joints, when possible.

### Limited joint types

Only three Fusion joint motion types are translated to MuJoCo:

- **Rigid** — no joint element is emitted; the bodies are welded together.
- **Revolute** — exported as a MuJoCo `hinge` joint.
- **Slider** — exported as a MuJoCo `slide` joint.

All other Fusion joint types (cylindrical, ball, pin-slot, planar, etc.) are treated as rigid and will not produce any MuJoCo joint element. Joints of unsupported types will not move in simulation.

Joint limits are exported only when both the minimum and maximum limits are explicitly enabled in the Fusion joint dialog. If either limit is disabled, no `range` attribute is written and the joint is treated as unlimited.

### Appearance is applied at the component level

Color, roughness, and metalness are read from the appearance assigned to the component occurrence (or, as a fallback, the first visible body or the component material). If individual bodies within a component have different appearances, only one appearance is used for the entire component in the MJCF output.

Textures and image-based patterns are not supported — only solid colors and PBR scalar values (roughness, metalness) are exported.
