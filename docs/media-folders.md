# Media Folders

Media Folders reads media you already keep in folders and offers it for what a game is missing.

## Which folders

Each folder you add is read as one of:

- **PinUP Popper media** - a `POPMedia` folder, or the folder of one emulator inside it.
- **PinballX or PinballY media** - a `Media` folder, or the folder of one system inside it, with the
  Instruction Cards and Flyer Images every system shares.
- **Table folders with media** - a folder of VPX tables with a folder for each game, holding `(Backglass)
  name.png` style files or a `medias` folder.
- **Folder of files** - files named for the game and what they are, such as `Taxi - wheel.png` or
  `Taxi_backglass.mp4`.

VPinFE says which it found on the folder's row, with the number of games it found media for.

## How a game is matched

A file belongs to a game when its name is the game's folder name, or when its folder in a tables
folder carries the game's VPS id.  These are filled in on their own where **Get Media for New
Games** is on.

A file found only by another form of the name, such as the game's title or its table file's name,
is offered on the tab for this device in Add and Replace, marked **Name Match**.  It is never used unless you pick it.

## Order

Media Folders is first in the order under **Settings > Library > Media** when the first folder is added, so a
file you already have is used before one is fetched.  Move it to the bottom to use it only for what
no other source has.  It never flags a newer version.

## What it reads and what it sends

It reads the folders you add.  A list of what they hold is built when a folder is added, again each
day, and when you choose **Refresh**.  It sends nothing.  A folder it cannot read shows **Folder Not
Found** and offers nothing until it is back.

Adding or removing a folder asks the Owner to confirm.
