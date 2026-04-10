# Extracao de Eventos do Google Calendar

Script em Python para extrair eventos de uma ou mais agendas do Google Calendar e gerar um arquivo Excel (`.xlsx`).

## O que este projeto faz

- Autentica na API do Google Calendar com arquivo JSON de credenciais.
- Lê o ID da agenda pela variavel de ambiente `GOOGLE_CALENDAR_ID`.
- Permite filtrar por periodo (`--start` e `--end`).
- Exporta os eventos para Excel na pasta `data/`.

## Estrutura esperada

```text
agenda_extracao/
  credentials/
    credentials_gdrive.json
  data/
  .env
  .env.example
  exportar_agenda_google.py
  requirements.txt
```

## Requisitos

- Python 3.10+
- Ambiente virtual ja criado e ativo (`.venv`)

## Instalacao

```powershell
pip install -r requirements.txt
```

## Configuracao

1. Copie o exemplo de ambiente:

```powershell
Copy-Item .env.example .env
```

2. Edite o `.env` e defina o ID da agenda:

```env
GOOGLE_CALENDAR_ID=seu_id_da_agenda@group.calendar.google.com
```

Para multiplas agendas, separe por virgula:

```env
GOOGLE_CALENDAR_ID=agenda1@group.calendar.google.com,agenda2@group.calendar.google.com
```

## Execucao

Execucao simples:

```powershell
python exportar_agenda_google.py --credentials credentials/credentials_gdrive.json
```

Com nome do arquivo de saida:

```powershell
python exportar_agenda_google.py --credentials credentials/credentials_gdrive.json --output eventos.xlsx
```

Com filtro de periodo (ISO-8601):

```powershell
python exportar_agenda_google.py --credentials credentials/credentials_gdrive.json --start 2026-01-01T00:00:00Z --end 2026-12-31T23:59:59Z
```

## Saida

- O arquivo final e sempre salvo em `data/`.
- Exemplo: `data/eventos.xlsx`
- Datas exportadas em `start`, `end`, `created` e `updated` no formato `dd/mm/yyyy`.

## Campos exportados

Colunas geradas no Excel:

- `calendar_id`
- `calendar_name`
- `event_id`
- `status`
- `title`
- `event_description` (descricao do evento)
- `location`
- `start` (`dd/mm/yyyy`)
- `end` (`dd/mm/yyyy`)
- `all_day`
- `created` (`dd/mm/yyyy`)
- `updated` (`dd/mm/yyyy`)
- `organizer_email`
- `creator_email`
- `attendees_count`
- `recurring_event_id`
- `html_link`

## Solucao de problemas

- `Nenhum calendario encontrado para a credencial informada`:
  - Verifique se o calendario foi compartilhado com o email da service account.
  - Confirme se `GOOGLE_CALENDAR_ID` esta correto.
- `PermissionError` ao gerar Excel:
  - Feche o arquivo `.xlsx` se ele estiver aberto no Excel e execute novamente.

## Seguranca

- Nao exponha arquivos de credenciais em repositorios.
- Nao commite `.env` nem `credentials/credentials_gdrive.json`.
- Use placeholders em documentacao e exemplos.
