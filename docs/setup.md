# Setup — MT5 (Windows nativo OU Linux via Wine) + iPhone

> Nesta máquina (Linux) o MT5 roda via Wine em **modo portátil**: a pasta de
> dados é a própria pasta do programa,
> `~/.wine/drive_c/Program Files/MetaTrader 5/MQL5/`. Dá pra compilar sem
> abrir o MetaEditor:
> `cd ".../MetaTrader 5" && wine MetaEditor64.exe /portable /compile:"MQL5\Indicators\X.mq5" /log`

## 1. Indicadores no MT5

1. No MT5: `Arquivo → Abrir Pasta de Dados` → entra em `MQL5\`.
2. Copiar `mql5/Include/StateExport.mqh` para `MQL5\Include\`.
3. Copiar os 3 arquivos de `mql5/Indicators/` para `MQL5\Indicators\`
   e o `mql5/Services/AccountExport.mq5` para `MQL5\Services\`.
4. Abrir cada um no MetaEditor (F4) e compilar (F7). Zero erros esperado.
5. Colocar os 3 indicadores **_EXP** num gráfico qualquer (pode ser o mesmo
   gráfico dos originais; os _EXP substituem os originais — mesmo visual,
   só ganham o export).
6. Iniciar o serviço de conta: `Navegador (Ctrl+N) → Serviços →
   AccountExport → botão direito → Adicionar serviço → OK`. Ele roda sem
   gráfico e sobrevive a restart do terminal.
7. Conferir: em `MQL5\Files\app_state\` devem aparecer
   `css_state.json`, `ifm_state.json`, `atr_state.json` e
   `account_state.json` atualizando (CSS a cada ~5s, ATR a cada refresh do
   painel, IFM a cada refresh/60s, conta a cada ~2s).

> O terminal MT5 precisa ficar aberto com o gráfico carregado. Indicador só
> roda com o terminal aberto — colocar o MT5 na inicialização do Windows.

## 2. Backend

Esta máquina usa `uv` (não tem `python3-venv`):

```bash
cd backend
uv venv .venv
uv pip install -p .venv/bin/python -r requirements-dev.txt
cp .env.example .env
```

Editar `.env`:

- `MT5_FILES_DIR` = pasta `app_state` do MT5. Neste PC (Wine portátil):
  `/home/rhuan/.wine/drive_c/Program Files/MetaTrader 5/MQL5/Files/app_state`
- `API_TOKEN` = gere algo longo:
  `python -c "import secrets;print(secrets.token_urlsafe(32))"`
- `MOCK=0`
- `EXEC_ENABLED=1` só quando for operar de verdade (0 = só dry-run).

Rodar como **serviço systemd de usuário** (sobe junto com a sessão, reinicia
sozinho) — `~/.config/systemd/user/fm-app.service` já está versionado no
espírito do run.bat:

```bash
systemctl --user daemon-reload
systemctl --user enable --now fm-app.service
systemctl --user status fm-app.service      # active (running)
```

Teste local: `curl -s "http://localhost:8420/api/ping?token=SEU_TOKEN"` → `{"ok":true}`.
(`run.bat` continua servindo pro caso Windows nativo.)

## 3. Tailscale (acesso de qualquer lugar)

Tailscale já instalado; este PC (`rhuan-x99`) e o iPhone (`iphone-13`) já
estão no mesmo tailnet (`tail952c1e.ts.net`).

1. **Habilitar o Serve/HTTPS no tailnet** (uma vez, no admin — abre no
   navegador logado): `https://login.tailscale.com/f/serve`. Sem isso o
   passo abaixo responde "Serve is not enabled on your tailnet".
2. Publicar o backend com HTTPS válido (cert do próprio Tailscale, que o
   service worker/PWA do iOS exige):

```bash
tailscale serve --bg --https=443 localhost:8420
tailscale serve status     # deve listar https://rhuan-x99.tail952c1e.ts.net -> 127.0.0.1:8420
```

Só dispositivos do seu tailnet alcançam — nada exposto à internet pública.
Como o backend escuta em `127.0.0.1`, o Tailscale é a **única** porta de
entrada (nem a LAN vê a 8420 direto).

## 4. iPhone

1. Com o Tailscale do iPhone LIGADO, abrir no Safari:
   `https://rhuan-x99.tail952c1e.ts.net`
2. Colar o token (fica salvo no aparelho).
3. Compartilhar → **Adicionar à Tela de Início**. Pronto: abre como app,
   tela cheia, ícone próprio.

## 5. Segundo usuário (amigo com a conta dele)

O app é single-terminal: cada pessoa roda a **própria instância** na própria
máquina, com a própria conta MT5. Nada é compartilhado entre as duas — contas,
credenciais, ordens e token ficam isolados. Passo a passo pro amigo:

1. **Máquina dele** (Windows, ou Linux+Wine como aqui) com o MT5 dele logado
   no broker dele, e um PC que fique ligado enquanto ele usa.
2. Descompactar o `dist/fm-app.zip` (o projeto, sem segredos) e seguir deste
   doc: **seção 1** (indicadores + serviço + EA no MT5 dele), **seção 2**
   (backend: `uv`, `.env` PRÓPRIO — `MT5_FILES_DIR` da máquina dele,
   `API_TOKEN` gerado por ele, `EXEC_ENABLED=0` até querer operar), e o
   serviço systemd/`run.bat`.
3. **Tailscale dele**: cria a conta Tailscale dele (grátis), instala no PC e
   no celular dele, e roda o Serve como na seção 3 — vai gerar a URL dele
   (`https://MAQUINA-DELE.tailnet-dele.ts.net`). Ele NÃO entra no seu tailnet;
   cada um no seu, isolado.
4. **Celular dele**: seção 4, apontando pra URL dele e colando o token dele.

O que você entrega pra ele: o `dist/fm-app.zip` e este `docs/setup.md`. Nada
mais — nem token, nem `.env`, nem acesso à sua máquina. (Repare que o zip
inclui os indicadores `_EXP` patchados: você está compartilhando a lógica
deles junto; se não quiser, tire os `.mq5` proprietários antes de mandar.)

> Alternativa (não recomendada p/ execução): rodar a conta dele na SUA
> máquina exigiria 2º terminal MT5 + backend multi-inquilino (token por
> pessoa → pasta de estado + conta + magic do EA por usuário) e colocaria a
> conta/credenciais/ordens dele sob sua responsabilidade. Fugimos disso de
> propósito.

## 6. Auto-deploy (ligado ao GitHub)

Cada instância se atualiza sozinha: um timer systemd checa o GitHub a cada
2 min e, quando o branch de deploy (`master`) tem commit novo, puxa e
reinicia o backend. Merge um PR → em ~2 min a sua máquina E a do amigo já
estão no mesmo commit, sem webhook.

Instalar (uma vez, em cada máquina — precisa ter clonado o repo, não serve o
zip; e `gh auth login` feito):

```bash
cd ~/Documentos/fm-app
cp deploy/fm-app-update.service deploy/fm-app-update.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now fm-app-update.timer
systemctl --user list-timers fm-app-update.timer   # confere o próximo disparo
journalctl --user -u fm-app-update.service -f       # acompanha os updates
```

Regras de segurança do `deploy/update.sh`: usa `--ff-only` (nunca sobrescreve
commit local; se divergir, aborta e loga), reinicia só o backend, e **não
mexe no MT5**. Se o merge mudou um `.mq5` (indicador/EA), ele só AVISA no log —
recompile no MT5 e re-anexe à mão (mexer em EA com posição aberta é sensível).

Pausar o auto-update a qualquer momento:
`systemctl --user stop fm-app-update.timer` (religa com `start`).

> Trading ao vivo + auto-deploy: um bug mergeado chega automático nas duas
> instâncias. As travas da fase 3 (kill switch, dry-run, confirmação) impedem
> disparo automático de ordem, mas revise os merges com cuidado. Na dúvida,
> pause o timer antes de operar.

## Diagnóstico rápido

| Sintoma | Causa provável |
|---|---|
| Painel "sem dados" | Indicador _EXP não está num gráfico / caminho `MT5_FILES_DIR` errado |
| Painel "DESATUALIZADO" | Terminal MT5 fechado, ou mercado fechado (CSS/ATR param de recalcular) |
| Conta "offline" | Serviço `AccountExport` não iniciado / terminal fechado |
| Execução "EA não respondeu" | `OrderBridge` não está num gráfico com AutoTrading ligado (1º plano ~30s) |
| App não abre fora de casa | Tailscale desligado no iPhone |
| `tailscale serve` diz "not enabled" | Habilitar o Serve no admin (passo 3.1) |
| 401 | Token do `.env` ≠ token salvo no app (limpar dados do site no Safari) |
