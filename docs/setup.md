# Setup — PC de casa (Windows) + iPhone

## 1. Indicadores no MT5

1. No MT5: `Arquivo → Abrir Pasta de Dados` → entra em `MQL5\`.
2. Copiar `mql5/Include/StateExport.mqh` para `MQL5\Include\`.
3. Copiar os 3 arquivos de `mql5/Indicators/` para `MQL5\Indicators\`.
4. Abrir cada um no MetaEditor (F4) e compilar (F7). Zero erros esperado.
5. Colocar os 3 indicadores **_EXP** num gráfico qualquer (pode ser o mesmo
   gráfico dos originais; os _EXP substituem os originais — mesmo visual,
   só ganham o export).
6. Conferir: em `MQL5\Files\app_state\` devem aparecer
   `css_state.json`, `ifm_state.json`, `atr_state.json` atualizando
   (CSS a cada ~5s, ATR a cada refresh do painel, IFM a cada refresh/60s).

> O terminal MT5 precisa ficar aberto com o gráfico carregado. Indicador só
> roda com o terminal aberto — colocar o MT5 na inicialização do Windows.

## 2. Backend

```bat
cd backend
pip install -r requirements.txt
copy .env.example .env
```

Editar `.env`:

- `MT5_FILES_DIR` = caminho completo até `...\MQL5\Files\app_state`
  (a pasta que você viu no passo 1.6).
- `API_TOKEN` = gere algo longo:
  `python -c "import secrets;print(secrets.token_urlsafe(32))"`
- `MOCK=0`

Rodar: dois cliques em `run.bat`. Teste local no navegador do PC:
`http://localhost:8420` → colar o token → painéis ao vivo.

Inicialização automática: criar atalho do `run.bat` em
`shell:startup` (Win+R), ou tarefa no Agendador de Tarefas
("Ao iniciar sessão", executar em `backend\`).

## 3. Tailscale (acesso de qualquer lugar)

1. Instalar Tailscale no PC e no iPhone, logar na mesma conta.
2. No PC, HTTPS válido pro PWA:

```bat
tailscale serve --bg 8420
```

Isso publica `https://SEU-PC.SEU-TAILNET.ts.net` → `localhost:8420`,
com certificado válido (necessário pro service worker/PWA no iOS).
Só dispositivos do SEU tailnet alcançam — nada fica exposto à internet.

3. (Recomendado) No admin do Tailscale, ACL restringindo a porta ao seu iPhone.

## 4. iPhone

1. Com o Tailscale do iPhone LIGADO, abrir no Safari:
   `https://SEU-PC.SEU-TAILNET.ts.net`
2. Colar o token (fica salvo no aparelho).
3. Compartilhar → **Adicionar à Tela de Início**. Pronto: abre como app,
   tela cheia, ícone próprio.

## Diagnóstico rápido

| Sintoma | Causa provável |
|---|---|
| Painel "sem dados" | Indicador _EXP não está num gráfico / caminho `MT5_FILES_DIR` errado |
| Painel "DESATUALIZADO" | Terminal MT5 fechado, ou mercado fechado (CSS/ATR param de recalcular) |
| Conta "offline" | Terminal fechado, ou `MetaTrader5` pip não instalado no mesmo Python |
| App não abre fora de casa | Tailscale desligado no iPhone |
| 401 | Token do `.env` ≠ token salvo no app (limpar em Ajustes do site) |
