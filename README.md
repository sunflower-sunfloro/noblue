# noblue

## What noblue does

noblue takes the blue out of your screen. It runs on Linux, with X11.
(X11, or X for short, is one of the two systems that control what a
Linux screen shows. The other is Wayland.)

With noblue on, white shows as bright yellow, and blue shows as black.
Every other color keeps its red and green, so text stays bright and
sharp. noblue works underneath every program, at the graphics card.
So nothing a program draws can bring blue back.

## What you need

**Linux, with X11**, not Wayland. To see which one you have, open a
terminal. (A terminal is a window where you type commands. Look for
Terminal or Konsole among your programs.) Type this, and press Enter:

    echo $XDG_SESSION_TYPE

If it says `x11`, noblue can work for you. If it says `wayland`, it
cannot. Some login screens let you choose an X11 session (often named
"X11" or "Xorg") before you log in. If it says `tty`, open a terminal
from your desktop's own menu, and try again. If it prints nothing, you
most likely have X11.

**A 64-bit PC**, with an Intel or AMD chip (not ARM, like a Raspberry Pi).

## Getting it

1. Download the file named `noblue` from the
   [release page](../../releases/latest). It is the program itself.
2. Your browser probably saved it in your Downloads folder. Move it to
   your home folder: the folder named after you, which holds Downloads.
3. Let it run. In a terminal, type this, and press Enter. (`~` is
   short for your home folder.)

       chmod +x ~/noblue

To see which noblue you have, type `~/noblue version`. It prints a line
like `noblue: version 1.2`.

To replace an older noblue, stop its watch first (the `pkill` line
under "Turning it off"). Then do steps 1 to 3 again, and log out and
in again.

## Trying it once

Open a terminal, type `~/noblue`, and press Enter. White on your
screen turns yellow, and noblue prints a line like this:

    noblue: 1 screen, 0 with no color table, blue at most 0

That line means it worked. The blue stays out until something changes
it, like a screen being plugged in, or until you log out.

To keep it out, type `~/noblue watch` instead. The watch sets the
colors again each second, and whenever a screen changes. To stop it,
press Ctrl+C in its window (hold Ctrl, and press C), or close the
window. Stopping it does not bring blue back.

## Starting it at every login

Copy this whole line (it is one long line). Paste it into a terminal
with Ctrl+Shift+V, as it is, changing nothing in it, and press Enter.
It expects noblue in your home folder.

    mkdir -p ~/.config/autostart && printf '[Desktop Entry]\nType=Application\nName=noblue\nExec=/bin/sh -c "cd && exec ./noblue watch >> noblue.txt"\n' > ~/.config/autostart/noblue.desktop

It makes a file named noblue.desktop in ~/.config/autostart, the folder
of programs your desktop starts when you log in. What the watch says
goes in the file noblue.txt, in your home folder. Log out and in again
to start it. Running the line again does no harm.

**Use that start-up folder, and nothing else.** Do not put noblue in
`~/.xprofile`, or in the login screen's own settings, like LightDM's
`display-setup-script`. You could be unable to log in.

## Checking it works

- Look at the screen. White should look yellow.
- Type `pgrep -a noblue` and press Enter. A line ending in "noblue
  watch" means the watch is running.
- Type `cat ~/noblue.txt` and press Enter. The last line should be
  like the one under "Trying it once".

That line is a pass: 1 screen or more, 0 with no color table, and blue
at most 0. Any other line is a fail, and says why. For example, "blue
at most 40000" means some blue is still there, maybe from a night
light. (The number runs from 0, no blue, to 65535, full blue.)
The watch prints a line only when what it finds changes. So the pass
line again, on its own, means the blue is gone again.

## Turning it off

Type these two lines in a terminal, each followed by Enter:

    pkill -x noblue
    ~/noblue off

The first stops the watch. The second puts blue back. Stop the watch
first, or it takes the blue out again within a second.

For good, also delete the start-up file, and then log out and in:

    rm ~/.config/autostart/noblue.desktop

A color profile loaded before noblue is not brought back by `noblue
off`. Load it again.

## What noblue cannot do

Please read these before you rely on noblue.

- **Before you log in:** the start-up screens, the boot menu, the login
  screen and the text consoles (Ctrl+Alt+F3) are not covered.
- **Other sessions** ("Switch user"), and lock screens that some
  desktops show through the login screen: not covered.
- **Wayland:** not covered. noblue works only with X11.
- **Over the network:** not covered. A desktop shown on another
  computer (like Xvnc or xrdp) can keep blue, even with a pass line.
- **NVIDIA's own driver:** not tried. The check may fail, blue or not.
- **Laptops with two graphics cards:** not tried. noblue leaves a
  sleeping card alone, but if that fails, the watch may keep it awake,
  which uses up the battery faster.
- **The monitor's own messages and menus** may flash blue. Many
  monitors can turn their messages off.
- **A sleeping monitor** gives a fail line until it wakes.
- **The mouse pointer and video, on some older cards,** can keep their
  blue. Look at a white pointer to check.
- **HDMI** may glow faintly in every color, blue too. Set the card or
  the screen to full range. On Intel cards, this sets the card until
  you log out (in place of HDMI-1, put a name that `xrandr` lists):

      xrandr --output HDMI-1 --set "Broadcast RGB" "Full"
- **Some TVs** can show a trace of blue, a level or two out of 255.
- **A night light** can bring blue back for a moment, until the watch
  takes it out again. A night light may be left on, as a fallback.
- **A screen just plugged in or turned on** can show blue for a
  moment, until the watch sets its colors.
- **The screen's own light:** an LCD's backlight can leak a little blue.
- **Older Linux (before about 5.8):** rarely, the screen can stay
  black when you switch back from a text console.
- **Screenshots** still show blue. Look at the screen itself.

## For programmers

noblue is one file of fasmg source (fasmg is the flat assembler g). To
build it (INCLUDE tells fasmg where its x86 package is):

    INCLUDE=/path/to/fasmg/packages/x86/include fasmg noblue.asm noblue
    chmod +x noblue

To run the tests, from noblue's folder, with fasmg and INCLUDE set as
for building:

    python3 -I tests/noblue.py

A pass ends "142 checks, 0 failed". The tests need a Linux feature
named ptrace, which some containers forbid.

## Where noblue lives now

This GitHub copy of noblue gets no updates after January 5, 2027. Its
maker is moving away from GitHub, which Microsoft owns. For questions,
bug reports, or to say how noblue worked for you, please post in the
flat assembler forum's noblue thread:
https://board.flatassembler.net/topic.php?t=24444. Where noblue goes
next will be posted there too.

## License

Copyright (C) 2026 the noblue project. GPL version 3 only (LICENSE).
No warranty.
