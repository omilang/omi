<p align="center">
  <img src="logo.png" alt="OmiLang Logo" width="300">
</p>

<h1 align="center">Omi Programming Language</h1>

<p align="center">
  An interpreted programming language built with Python
</p>

<p align="center">
  Fork of <a href="https://github.com/keenigithub/glowlang">GlowLang</a>
</p>
<p align="center">
  <a href="https://github.com/OmiLang/docs">Documentation</a> ·
  <a href="https://github.com/OmiLang/Omi/discussions">Discussions</a> ·
  <a href="https://github.com/OmiLang/VSCode-Extension">VS Code Extension</a>
</p>

---

## Quick Start

### Run with Docker

With Docker installed, use the image from GitHub Container Registry to run an
Omi file in your current directory or start the interactive console:

```bash
docker run --rm -v "$PWD:/app" ghcr.io/omilang/omi:2.0.0 run example.omi
docker run --rm -it ghcr.io/omilang/omi:2.0.0
```

The image includes Python and Omi. Stable GitHub releases publish a Linux
`amd64` image tagged with the release version. On Linux, if your program needs
to write to the mounted directory, you can add `--user "$(id -u):$(id -g)"`
to run it with your host user ID.

### Install from PyPI

Requires [Python](https://www.python.org/downloads/) 3.11 or newer for local installation.

```bash
pip install omilang
```

### Install from source

```bash
git clone https://github.com/OmiLang/Omi.git
cd Omi
pip install -e .
```

Launch interactive console:

```
omi
OmiShell >>>
```

Run a file:

```
OmiShell >>> run example.omi
```

or

```
omi run example.omi
```

### Build a standalone executable

Install the build extra and build on the target operating system:

```sh
python -m pip install "omilang[build]"
omi build main.omi -o mytool
```

From a checkout, install with `python -m pip install ".[build]"` or use
`python shell.py build` with PyInstaller available in that Python environment.
The output is `mytool` on Linux and `mytool.exe` on Windows. The executable contains
Python and Omi. On Linux, match the target architecture and provide compatible
system libraries, including glibc and zlib.

Local Omi imports are included automatically. The entry point's directory is the
default project root. Use `--project-root` if imports need a common parent directory.
Use repeatable `--add-data` and `--python-module` options for resource paths and
Python modules that the program imports at runtime:

```sh
omi build main.omi -o mytool --add-data assets --python-module requests
```

Install the declared Python dependencies in the build environment. Resource paths
passed to `--add-data` are relative to the project root. In Omi code,
`paths.resource("assets/template.txt")` from `omi:paths` resolves a path relative to
the Omi file making the call. Ordinary file paths still use the caller's working
directory, so relative output files are written there.

<!-- js highlights OmiLang syntax better than plain text -->

### Hello World

```js
print("Hello, World!")
```

```js
println("Hello, World!")
```

```js
output("Hello,", "World!")
```

## Example

Run the [factorial example](example.omi) with `omi run example.omi`.

```js
func factorial(n: int): int
  if n <= 1: return 1
  return n * factorial(n - 1)
end

// Factorial from 1 to 6
for i = 1 to 6
  println(factorial(i))
end
```

```js
@import "omi:system" as sys
@set sys.username as user

func greet(name: string): void
  println("Hello, " + name + "!")
  return
end

var name: string = user

greet(name)
```
