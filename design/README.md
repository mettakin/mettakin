# Design sources

`og.html` is the source of `static/og.png`, the image shown when someone shares a Mettakin link. A public story has its own, drawn by `experiences/share_image.py` in the same colors. To change it, edit the HTML and render it again:

```sh
google-chrome --headless --hide-scrollbars --window-size=1200,627 --screenshot=static/og.png "file://$PWD/design/og.html"
```
