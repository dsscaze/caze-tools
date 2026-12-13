import email
import re
from email import policy
from html.parser import HTMLParser
from pathlib import Path

import click

# Elementos sem tag de fechamento
VAZIOS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Conteúdo que não faz parte do texto da página
IGNORADOS = {"button", "footer", "form", "head", "header", "nav", "noscript", "script", "select", "style", "svg"}
BLOCOS = {"blockquote", "div", "main", "ol", "p", "section", "table", "ul"}


def ler_html(caminho):
    """Retorna o HTML da página salva dentro do arquivo MHTML."""
    with open(caminho, "rb") as f:
        mensagem = email.message_from_binary_file(f, policy=policy.default)

    parte = next((p for p in mensagem.walk() if p.get_content_type() == "text/html"), None)
    if parte is None:
        raise click.ClickException("Nenhum conteúdo HTML encontrado. O arquivo é um MHTML válido?")

    bruto = parte.get_payload(decode=True)
    charset = parte.get_content_charset()
    if not charset:
        meta = re.search(rb"charset=[\"']?([\w-]+)", bruto[:5000])
        charset = meta.group(1).decode() if meta else "utf-8"

    try:
        return bruto.decode(charset, errors="replace")
    except LookupError:
        return bruto.decode("utf-8", errors="replace")


class ConversorMarkdown(HTMLParser):
    """Converte HTML em Markdown simples, identificando o texto riscado (revogado)."""

    def __init__(self, raiz=None, vigente=False):
        super().__init__()
        self.raiz = raiz  # id ou tag que delimita o conteúdo principal
        self.vigente = vigente  # descarta o texto riscado
        self.pilha = []
        self.trechos = []

    def dentro(self, marca):
        return any(marca in marcas for _, marcas in self.pilha)

    def emitir(self, texto, riscado=False):
        if self.dentro("ignorado") or (self.raiz and not self.dentro("raiz")):
            return
        if self.dentro("celula"):
            texto = texto.replace("\n", " ")
        self.trechos.append((texto, riscado))

    def handle_starttag(self, tag, attrs):
        if tag in VAZIOS:
            if tag == "br":
                self.emitir("\n")
            return

        attrs = dict(attrs)
        marcas = set()
        if tag in IGNORADOS:
            marcas.add("ignorado")
        if tag in ("del", "s", "strike") or "line-through" in (attrs.get("style") or ""):
            marcas.add("riscado")
        if tag in ("td", "th"):
            marcas.add("celula")
        if self.raiz and self.raiz in (tag, attrs.get("id")):
            marcas.add("raiz")
        self.pilha.append((tag, marcas))

        if tag in BLOCOS:
            self.emitir("\n\n")
        elif re.fullmatch("h[1-6]", tag):
            self.emitir("\n\n" + "#" * int(tag[1]) + " ")
        elif tag == "li":
            self.emitir("\n- ")
        elif tag == "tr":
            self.emitir("\n| ")

    def handle_endtag(self, tag):
        for i in range(len(self.pilha) - 1, -1, -1):
            if self.pilha[i][0] == tag:
                if tag in ("td", "th"):
                    self.emitir(" | ")
                del self.pilha[i:]
                if tag in BLOCOS or re.fullmatch("h[1-6]", tag):
                    self.emitir("\n\n")
                return

    def handle_data(self, data):
        riscado = self.dentro("riscado")
        if riscado and self.vigente:
            return
        self.emitir(re.sub(r"\s+", " ", data), riscado)

    def markdown(self):
        saida = []
        riscados = []

        def fechar_riscado():
            # Agrupa trechos riscados vizinhos em um único ~~...~~
            junto = "".join(riscados)
            miolo = junto.strip()
            saida.append(junto.replace(miolo, f"~~{miolo}~~", 1) if miolo else junto)
            riscados.clear()

        for texto, riscado in self.trechos:
            if riscado and "\n" not in texto:
                riscados.append(texto)
            else:
                fechar_riscado()
                saida.append(texto)
        fechar_riscado()

        md = "".join(saida).replace("\xa0", " ")
        md = re.sub(r"[ \t]+", " ", md)
        md = re.sub(r" ?\n ?", "\n", md)
        md = re.sub(r"(?m)^(\|[| ]*|- *)\n", "", md)  # linhas de tabela e itens vazios
        return re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"


def converter(html, vigente=False):
    """Converte o HTML em Markdown, priorizando a área principal da página."""
    if re.search(r"\bid=[\"']content[\"']", html):
        raiz = "content"
    elif "<main" in html:
        raiz = "main"
    else:
        raiz = None

    conversor = ConversorMarkdown(raiz, vigente)
    conversor.feed(html)
    conversor.close()
    return conversor.markdown()


@click.command("mhtml2md")
@click.argument("arquivo", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("-o", "--output", type=click.Path(dir_okay=False, path_type=Path), default=None,
              help="Arquivo de saída (padrão: <arquivo>.md).")
@click.option("--vigente", is_flag=True, default=False,
              help="Remove o texto riscado (revogado) em vez de marcá-lo com ~~.")
def mhtml2md(arquivo, output, vigente):
    """
    Converte uma página salva em MHTML para Markdown, pronto para leitura por IA.

    Exemplo: czt mhtml2md resolucao.mhtml --vigente
    """
    destino = output or arquivo.with_suffix(".md")
    md = converter(ler_html(arquivo), vigente)
    destino.write_text(md, encoding="utf-8")
    click.echo(f"{len(md)} caracteres extraídos em {destino}")
