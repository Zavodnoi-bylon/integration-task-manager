# Публикация в GitLab

По запросу владельца от 2 декабря 2026 актуальная версия проекта отправляется
в GitLab `igamingtech/integration_task_manager`, ветка `main`.

- Web: https://gtx.fuckenkraken.com/igamingtech/integration_task_manager
- Remote: `gitlab`.
- SSH: `ssh://git@gtx.fuckenkraken.com:2222/igamingtech/integration_task_manager.git`.
- Доступ требует VPN. GitHub remote `github` сохраняется отдельным назначением.

В checkout настроен `core.sshCommand` с Windows OpenSSH, отдельным ключом GitLab
и строгой проверкой host key. Общая команда `ssh` без этой настройки может выбрать
другой клиент или ключ. Приватные ключи и credentials не копируются в репозиторий.

## Проверка и отправка

```powershell
git status --short
git fetch --no-tags gitlab main
git rev-list --left-right --count gitlab/main...HEAD
git push gitlab HEAD:refs/heads/main
git ls-remote gitlab refs/heads/main
git rev-parse HEAD
```

Публикация сохраняет историю: перед отправкой remote main должен быть предком
локального HEAD. При расхождении сначала проверяются отдельные коммиты GitLab.
После отправки SHA удалённой main сверяется с локальным HEAD.

Исходная main на момент проверки: `9e822ca` от 6 ноября; локальная история
содержала 64 последующих коммита до `2a57fcf`. Она включает подтверждённый владельцем
Mini App release `f356676` и эквивалентную production-правку approval `c2a6379`
(production bot commit `d94a465` был отдельным cherry-pick той же правки).
Рабочие env, БД, session-файлы, дампы и runtime credentials в публикацию не входят.

Это отправка исходников. Она не требует смены production images или перезапуска
сервисов. Проверенные релизы и тесты перечислены в `STATUS.md`.
