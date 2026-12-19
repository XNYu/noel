<p align="center"><img src="site/img/tree.webp" width="300" alt="Noël: a ginger cat asleep under a tiny Christmas tree"></p>

<h1 align="center">Noël</h1>

<p align="center">A cat who won't wake up, under a tiny tree on your Mac desktop.</p>

<p align="center">
  <a href="https://github.com/XNYu/noel/releases/download/v1.4/Noel-1.4.dmg"><b>Download Noël 1.4</b></a> ·
  <a href="https://noel.nan.it.com">Website</a>
</p>

## What it does

| Tap the cat | Hang gifts | Let it snow |
|:---:|:---:|:---:|
| <img src="docs/yawn.gif" width="300" alt="The cat yawns, then goes back to sleep"> | <img src="docs/hang.gif" width="160" alt="Tapping a gift in the tray hangs it on the tree"> | <img src="docs/snow.gif" width="160" alt="Snow piles up on the branches"> |
| She yawns or swishes her tail, then goes back to sleep. | Get 15 random gifts and hang them on the branches. | Snow, starlight or a golden glow every few minutes. |

<p align="center"><img src="site/img/gifts-real.webp" width="560" alt="Gifts hung on the tree, with the gift tray beside it"></p>

Right-click the tree and open **Cat → Coat** to choose Ginger, Calico, Black, Tuxedo or Brown Tabby & White.

<p align="center">
  <img src="site/img/coat0.webp" width="150" alt="Ginger">
  <img src="site/img/coat1.webp" width="150" alt="Calico">
  <img src="site/img/coat2.webp" width="150" alt="Black">
  <img src="site/img/coat3.webp" width="150" alt="Tuxedo">
  <img src="site/img/coat4.webp" width="150" alt="Brown Tabby &amp; White">
</p>

- Drag the tree to spin it; double-click to face front.
- Drag the wooden base to move it. It remembers where you put it.
- Wind the clockwork key for a surprise.
- Right-click, or use the menu bar icon, for Gifts, Cat, Appearance and Position.

## Install

1. Download [Noel-1.4.dmg](https://github.com/XNYu/noel/releases/download/v1.4/Noel-1.4.dmg) and drag **Noël** to Applications.
2. If macOS blocks the first launch, go to **System Settings → Privacy & Security** and click **Open Anyway**.

Requires macOS 14 or later on Apple silicon.

## Build from source

```sh
git lfs pull
make app   # builds and signs Xmas.app locally
make run
```

The first full build needs Xcode and Blender 5.3. `make logic-check` runs the tests without Blender or a desktop. Full build and art pipeline notes (Chinese) are in [docs/DEVELOPMENT.zh.md](docs/DEVELOPMENT.zh.md).

## License

Code is [MIT](LICENSE). Artwork and media (`Art/`, `site/img/`, `docs/*.gif`) are [CC BY-NC 4.0](LICENSE-ART): share and remix with credit, no commercial use.

## Credits

One motion-reference gesture adapts a script from [desktop-cat](https://github.com/Sadat-Rakib/desktop-cat) (MIT). See [Tools/RhythmLicense.txt](Tools/RhythmLicense.txt).
