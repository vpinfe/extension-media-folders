# Media Folders

An official extension for [VPinFE](https://github.com/vpinfe/vpinfe).  It reads media you already keep in folders - a Popper `POPMedia` folder, a PinballX or PinballY `Media` folder, another VPX tables folder, or a folder of files named for the game - and offers it for what a game is missing.

It comes with VPinFE and is on from the start.  With no folders added it does nothing.  It reads your folders and sends nothing.

## What it does

- **Fills what is missing.**  Where **Get Media for New Games** is on, a game that has no file for a slot gets one from your folders before anything is fetched online, and **Copy Missing Media…** on its page does the same for the games already in the library.  A file you added is never replaced.
- **Offers files to pick from.**  The **On** tab, followed by this device's name, in Add and Replace lists what your folders hold for a slot, under the folder's name.  A file found only by another form of the game's name is marked **Name Match** and is never used on its own.
- **Leaves your folders alone.**  Nothing in them is moved, renamed, changed or deleted.  A file you use is copied into your tables folder, so it takes its space twice.

To use it, add a folder in its panel under **System > Extensions**.  To stop using it, remove its folders there, or turn it off under **Settings > Library > Media**.

See [docs/media-folders.md](docs/media-folders.md) for the details.
