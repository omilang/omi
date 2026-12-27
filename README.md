<p align="center">
  <img src="logo.png" alt="OmiLang Logo" width="300">
</p>

<h1 align="center">Omi Programming Language</h1>

<p align="center">
  An interpreted programming language built with Python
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
docker run --rm -v "$PWD:/app" ghcr.io/omilang/omi run example.omi
docker run --rm -it ghcr.io/omilang/omi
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

## Skill

The `omi` skill gives AI coding agents local documentation for writing, reviewing, and testing Omi code. It covers language syntax, standard-library APIs, and CLI workflows.

Run this from your project directory and select your agent when prompted.

```bash
npx --yes skills@latest add https://docs.omilang.fun/omi-skill.tar.gz
```

[Detailed installation and usage guide](https://docs.omilang.fun/skill/)

## Example

Run the [factorial example](example.omi) with `omi run example.omi`. The numeric loop excludes its upper bound.

```js
func factorial(n: int): int
  if n <= 1: return 1
  return n * factorial(n - 1)
end

// Factorial from 1 to 6
for i = 1 to 7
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