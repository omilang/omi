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

> Requires [Python](https://www.python.org/downloads/) >= 3.11

### Install from PyPI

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

Run the [Omi 2.0 syntax example](tests/syntax.omi) with `omi run tests/syntax.omi`.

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
