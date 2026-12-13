import os
import shutil
import sys
from pathlib import Path

import click

EXTENSOES = (".mhtml", ".mht")
CHAVE = r"HKEY_CURRENT_USER\Software\Classes\SystemFileAssociations\{ext}\shell\caze-tools"
# (nome da chave, texto no menu, opções do mhtml2md)
ITENS = (
    ("md", "Converter para .md", ""),
    ("md-vigente", "Converter para .md (só texto vigente)", " --vigente"),
)


def texto_reg(valor):
    """Escapa um valor de texto para o formato .reg."""
    return '"' + valor.replace("\\", "\\\\").replace('"', '\\"') + '"'


def gerar_reg(czt, remover=False):
    """Monta o conteúdo do .reg que instala (ou remove) o submenu caze-tools."""
    linhas = ["Windows Registry Editor Version 5.00", ""]
    for ext in EXTENSOES:
        chave = CHAVE.format(ext=ext)
        if remover:
            linhas += [f"[-{chave}]", ""]
            continue

        linhas += [f"[{chave}]", '"MUIVerb"="caze-tools"', '"SubCommands"=""', ""]
        for nome, titulo, opcoes in ITENS:
            # "|| pause" mantém a janela aberta apenas quando há erro
            comando = f'cmd.exe /s /c ""{czt}" mhtml2md "%1"{opcoes} || pause"'
            linhas += [
                f"[{chave}\\shell\\{nome}]",
                f"@={texto_reg(titulo)}",
                "",
                f"[{chave}\\shell\\{nome}\\command]",
                f"@={texto_reg(comando)}",
                "",
            ]
    return "\n".join(linhas)


@click.command("menu")
@click.option("--remover", is_flag=True, default=False, help="Remove o submenu do Explorer.")
def menu(remover):
    """
    Adiciona o submenu caze-tools ao clicar com o botão direito em arquivos MHTML (Windows).

    Gera um arquivo .reg e o abre para você confirmar a alteração no registro.
    """
    if sys.platform != "win32":
        raise click.ClickException("O menu de contexto está disponível apenas no Windows.")

    czt = shutil.which("czt")
    if not czt and not remover:
        raise click.ClickException("Comando 'czt' não encontrado no PATH.")

    # Na pasta do usuário: o Python da Microsoft Store isola o que é gravado em AppData
    destino = Path.home() / ("caze-tools-menu-remover.reg" if remover else "caze-tools-menu.reg")
    destino.write_text(gerar_reg(czt, remover), encoding="utf-16")
    click.echo(f"Arquivo gerado: {destino}")
    click.echo("Confirme a importação na janela do Editor do Registro.")
    os.startfile(destino)
