<img width="1112" height="584" alt="Sem título" src="https://github.com/user-attachments/assets/8157ae73-c8bf-4a7d-9b37-5040d9af9762" />

Um menu pessoal para o terminal, que vou customizando conforme os projetos que crio ao longo do tempo.

Tudo é configurado num único arquivo, [config/menu.toml](config/menu.toml): nome, cores, banner, logo e as opções do menu. Cada opção chama uma função Python da pasta `modules/` ou um comando do sistema.

A tela inicial mostra um banner, um logo e as informações do computador no estilo do neofetch (sistema, CPU, memória, discos, IP...).

- Feito em **Python 3.11+**, só com a biblioteca padrão (nada para instalar com `pip`)
- Funciona em **Windows**, **Linux** e **macOS**

## Como usar

**Windows (PowerShell ou CMD)**

```powershell
.\launch.cmd
```

**Linux / macOS**

```bash
chmod +x launch.sh
./launch.sh
```

Digite `/tools` (ou `ferramentas`, `f`) para abrir a lista de ferramentas e escolha pelo número (`1` ou `01`). Comandos: `/back` volta, `/menu` vai para o início, `/help` mostra a ajuda e `/exit` sai.

## Ferramentas

| # | Ferramenta | O que faz |
|---|---|---|
| 01 | Zalgo Generator | Transforma um texto em "texto amaldiçoado" (Z̷a̶l̴g̸o̵) e copia para a área de transferência |
| 02 | ASCII Generator | Converte uma imagem `.png` em arte ASCII ou braille, com opção de salvar em `.txt` |

Para adicionar uma ferramenta, crie um arquivo em `modules/` com uma função `run(ctx)` e registre no `menu.toml`, dentro de Ferramentas:

```python
# modules/minha_ferramenta.py
def run(ctx):
    nome = ctx.ask(" Seu nome: ")
    ctx.msg.success(f"Olá, {nome}!")
```

```toml
  [[menu.items.items]]
  title = "Minha Ferramenta"
  slug = "minha"
  description = "o que ela faz"
  action = "minha_ferramenta:run"
```

## Estrutura

```text
├── config/
│   ├── menu.toml       configuração do menu (opções, cores, textos)
│   ├── banner.txt      banner do topo
│   └── logo.txt        desenho ao lado das informações
├── modules/            as ferramentas (zalgo.py, ascii_art.py...)
├── menu_core/          o motor do menu
│   ├── menu.py         laço de navegação
│   ├── config.py       leitura e validação do menu.toml
│   ├── panel.py        tela principal (banner, logo e informações)
│   ├── renderer.py     prompt e tema clássico
│   ├── sysinfo.py      informações do computador
│   ├── actions.py      execução das funções e comandos
│   └── ...             cores, mensagens, compatibilidade com o sistema
├── tests/              testes automatizados
└── launch.cmd / launch.sh
```

## Limitações conhecidas

- A navegação é só por digitação: não há setas nem autocompletar.
- O banner e o logo precisam de um terminal com fonte Unicode e pelo menos 80 colunas de largura; em terminais menores aparece uma versão reduzida.
- Algumas informações do computador dependem do sistema: no Linux a GPU só aparece se o `lspci` estiver instalado. Um campo que não pode ser lido simplesmente não aparece.
- No Windows, fechar o menu pelo Gerenciador de Tarefas encerra o processo na hora, sem a mensagem de saída.
- O Python 3.10 funciona apenas com configuração em `.json` (o `.toml` exige 3.11+).

## Licença

MIT. Veja [LICENSE](LICENSE).
