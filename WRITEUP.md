# expreval write-up

## How I approached it

I built this with Claude Code, using the superpowers plugin, which pushes you to brainstorm
and plan before any code gets written, and I worked through it in stages rather than asking
for everything at once.

I started from the assignment PDF and told Claude to build it with me, and to stop and ask
whenever something was unclear instead of guessing. I came in with two ideas I wanted in the
engine: read each expression once and reuse it, instead of re-reading it every single time,
and do the easy math up front (turn something like 2 + 3 into 5 while reading the
expression, so it isn't worked out again on every run).

From there the flow was: brainstorm the vague parts of the assignment and settle them one at
a time, write a short design document and a step-by-step build plan, review both, then build
it piece by piece with a test for each piece. Keeping it simple was a rule I kept repeating:
don't over-build, don't repeat code, give each part one job.

## What I decided vs what Claude did

I made the calls about direction and behavior. I picked Python. I brought the two
performance ideas above, and we talked through the general plan for reusing expressions,
including the simple rule that when it fills up it throws out the oldest one to make room. I
decided how missing and empty values should behave (more on that below). For "define and
use functions" we went with the simple version: you hand the engine your own functions by
name and use them inside any expression. I also chose to keep the word forms and / or / not
rather than symbols, and to not treat true and false as numbers.

One place I'm glad I pushed back was making it safe to run from many threads at once. Claude
first gave me a fairly involved version that rebuilt the whole set of saved expressions and
swapped it out every time a new one was added. I asked why it had to be that complicated,
and it turned out that with the way Python works it doesn't need to be: we keep one shared
set, let every thread read it freely without waiting, and only pause for a moment when a
genuinely new expression has to be added. Same speed, far fewer moving parts.

Claude did the actual building and the technical detail underneath those calls: the code
that reads and runs an expression, the exact way the saving and reuse works, the math and
text handling, and the tests. At each fork it laid out the options and trade-offs, and I
picked.

## The vague parts, and what I chose

A few requirements were left open on purpose, so here is what I settled on.

Missing and empty values: if a variable isn't provided, it counts as empty. You can check
whether it's empty, and use it if possible. 
But if you try to do math with it, you get a clear error that tells you which variable was missing. 
I did this on purpose. The alternative, quietly treating a missing value as 0, 
is exactly the kind of thing that hides bugs for weeks.

Strings handling: you can write text, join two pieces with +, and check whether two are
equal. I left out anything fancier, and mixing text with numbers (like "a" + 1) is an error
rather than a silent guess.

Functions: you give the engine your own functions once, by name, and use them inside any
expression.

## Using the library

`pip install -e .`, then:

```python
from expreval import Engine

e = Engine(functions={"double": lambda x: x * 2})
e.evaluate("x > 0 ? double(x) : 0", {"x": 5})                          # 10
e.evaluate('first + " " + last', {"first": "ada", "last": "lovelace"}) # "ada lovelace"
e.evaluate("score == null ? 0 : score", {})                           # 0
```

It supports arithmetic, comparisons, the logical words and/or/not, an if/else (ternary),
text, true/false, empty values, and both built-in and your own functions. It is safe to
call from many threads at once and reuses parsed expressions automatically. Mistakes come
back as ParseError for a bad expression and EvaluationError for a problem while running,
both under one ExprError type. The README has the full reference.
