# AGENTS.md

Instructions for Codex (ChatGPT), Kimi Code and other agents that read `AGENTS.md`.

## Где вести разработку

1. В начале сессии, до чтения `HANDOFF.local.md` и любых изменений, проверь корень через `git rev-parse --show-toplevel`. Разработка разрешена только в `%USERPROFILE%\Documents\Project\LowLife.extension` и его связанных рабочих деревьях. Сверяй их по `git worktree list` из репозитория разработки.
2. Если сессия открыта в `%APPDATA%\pyRevit\Extensions\LowLife.extension` или его подкаталоге, автоматически перейди в репозиторий разработки. Прочитай его инструкции и используй его пути для всех команд, правок и передачи состояния. Если репозиторий недоступен, сообщи об этом и не меняй установленную копию.
3. Установленная копия pyRevit должна оставаться на `main`. Не редактируй её файлы, не создавай там ветки разработки, не переключайся на них и не делай коммиты. Если обнаружены локальные правки или другая ветка, сохрани текущее состояние без изменений и сообщи пользователю.
4. Проверяй код из рабочей копии через Revit MCP. Обновляй установленное расширение только из `main` официального репозитория GitHub через механизм обновления LowLife или менеджер расширений pyRevit. Не копируй файлы из рабочей папки в установку.

## Синхронизация рабочей папки

- После проверки корня, до начала разработки, проверь основную папку `%USERPROFILE%\Documents\Project\LowLife.extension` через `git status -sb`. Она остаётся на `main`. В связанных рабочих деревьях сохраняй их ветки и незавершённые изменения.
- Для синхронизации основной папки с официальным GitHub запусти из неё `pwsh -NoProfile -File .\tools\Sync-LowLife.ps1`. Если PowerShell 7 недоступен, проверь origin, выполни `git fetch origin main` и только на чистой `main` без локальных коммитов и активных операций Git выполни `git merge --ff-only --no-overwrite-ignore origin/main`. При ошибке или расхождении сообщи пользователю. Не делай автоматический reset, stash, rebase или push.
- Разрабатывай в отдельной ветке в связанном рабочем дереве. Для новой задачи создавай его от актуальной `origin/main`. После слияния PR повтори синхронизацию основной папки. Установленная копия pyRevit обновляется отдельно.
- [Настройка автоматической синхронизации Windows](docs/git-sync.md).

## Project rules

The full project guide is [CLAUDE.md](CLAUDE.md) — read it completely before any change and follow it
exactly as if it were written here (it is named for Claude Code, but every rule applies to any agent:
repo layout, Python 2/3 compatibility shims, i18n, settings plumbing, icons, tests, never committing real
parameter names). Tests: `python -m pytest tests` (see `tests/README.md`).

## Повторное использование кода — обязательно

Перед добавлением новой функции:
1. Прочитай `lib/README.md` и найди в репозитории существующие реализации той же задачи.
2. Если подходящая функция есть — используй её через импорт. Запрещено копировать её тело
   или писать аналог под другим именем.
3. Если существующей функции не хватает возможностей — расширь её с сохранением текущего
   поведения и используй во всех затронутых местах.
4. Отдельную реализацию допускается создавать только после проверки, что готовую функцию
   нельзя применить или разумно расширить. Причину укажи в отчёте.

Перед завершением проверь все добавленные функции на дублирование. В отчёте перечисли
использованные общие функции и обоснуй новые.

## Handoff between agents

The user switches between Claude Code, Codex and Kimi Code when one of them runs out of limits, and continues the
same task in the other. The shared state lives in `HANDOFF.local.md` at the repo root (gitignored via
`*.local.md`, never commit it).

- **At the start of a session** — if `HANDOFF.local.md` exists, read it, run `git status` / `git diff`,
  and continue from «Следующий шаг». Don't redo what «Сделано» lists.
- **When the user says «передай», «handoff», «сохрани состояние»** (or the limit is near) — rewrite
  `HANDOFF.local.md` by the template below: concise, concrete file paths, what is verified and how,
  what is not. Uncommitted work stays in the working tree; don't commit just to hand off.

```markdown
# Handoff — <date time>, from <Claude|Codex|Kimi>
## Задача
<what the user asked, in their words>
## Сделано
- <change> — <file> (проверено: <tests / Revit / only read>)
## Не сделано / следующий шаг
1. <next concrete step>
## Решения и договорённости
- <choices the user made, things not to do>
## Ветка и коммиты
<branch, committed or not, PR>
```

## Git workflow

Work on a branch, never commit to `main` directly. When the user asks to commit/push: commit, push the
branch, open a PR with `gh pr create` and merge it into `main` (`gh pr merge --merge`). Commit messages are
in Russian, like the existing history.

## Revit

Code can be run in the user's Revit 2024 through the Revit MCP servers when connected (see «Deploying/testing
a change» in CLAUDE.md). If Revit isn't reachable, say that the change was verified only by reading the code.
