"""Writes public/fichiers/registre-ia.xlsx, the free AI use register linked from /fr/registre-ia.

    pip install openpyxl && python scripts/build-register.py

Article numbers refer to Quebec's private sector privacy act (P-39.1, as amended by "Loi 25").
"""

from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

OUT = Path(__file__).parent.parent / "public/fichiers/registre-ia.xlsx"
ROWS = 100
HEADER_ROW = 4
LAW = "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1"
NOTHING = "Rien de signalé ici"

GREEN, CREAM, YELLOW, RED, INK = "17613F", "F4F3EF", "FFF1C9", "F8D9D3", "1C1B18"
LINE = Border(bottom=Side(style="thin", color="E3DFD5"), right=Side(style="thin", color="E3DFD5"))

YES_NO = ["Oui", "Non", "À vérifier"]
PLACES = ["Québec", "Ailleurs au Canada", "États-Unis", "Autre pays", "Inconnu"]
COLUMNS = [  # title, width, choices
    ("Outil", 26, None),
    ("À quoi il sert", 34, None),
    ("Équipe", 18, None),
    ("Personne responsable", 22, None),
    ("Fournisseur", 20, None),
    ("Type de compte", 17, ["Entreprise", "Personnel", "À vérifier"]),
    ("Données envoyées", 32, None),
    ("Renseignements personnels ?", 18, YES_NO),
    ("Où vont les données ?", 20, PLACES),
    ("Entente écrite ?", 14, YES_NO),
    ("ÉFVP faite ?", 14, YES_NO),
    ("Décide sans humain ?", 16, YES_NO),
    ("Personnes informées ?", 16, [*YES_NO, "Sans objet"]),
    ("Statut", 15, ["Approuvé", "À l'étude", "Interdit"]),
    ("Prochaine révision", 16, None),
    ("À faire", 62, None),
]
COL = {title: get_column_letter(i) for i, (title, _w, _c) in enumerate(COLUMNS, 1)}

EXAMPLES = [
    ("Assistant de rédaction", "Corriger et traduire des courriels", "Service à la clientèle", "Chef d'équipe", "Fournisseur A", "Personnel", "Noms et messages de clients", "Oui", "États-Unis", "Non", "Non", "Non", "Sans objet", "À l'étude"),
    ("Tri de candidatures", "Écarter des CV automatiquement", "Ressources humaines", "Direction RH", "Fournisseur B", "Entreprise", "CV complets", "Oui", "Ailleurs au Canada", "Oui", "Oui", "Oui", "Non", "À l'étude"),
    ("Générateur d'images", "Illustrer le blogue", "Marketing", "Direction marketing", "Fournisseur C", "Entreprise", "Descriptions d'images, aucun nom", "Non", "États-Unis", "Oui", "Non", "Non", "Sans objet", "Approuvé"),
]


def to_do(row: int) -> str:
    """The formula of the last column: what the answers of one row still call for."""
    cell = {title: f"{letter}{row}" for title, letter in COL.items()}
    personal = f'{cell["Renseignements personnels ?"]}="Oui"'
    place = cell["Où vont les données ?"]
    rules = [
        (f'{cell["Type de compte"]}="Personnel"', "Passer à un compte d'entreprise. "),
        (f'{cell["Renseignements personnels ?"]}="À vérifier"', "Vérifier s'il y a des renseignements personnels. "),
        (f'{place}="Inconnu"', "Demander au fournisseur où vont les données. "),
        (f'AND({personal},{cell["Entente écrite ?"]}<>"Oui")', "Obtenir une entente écrite. "),
        (f'AND({personal},{cell["ÉFVP faite ?"]}<>"Oui",{place}<>"",{place}<>"Québec",{place}<>"Inconnu")', "Faire l'ÉFVP avant d'envoyer ces données hors du Québec. "),
        (f'AND({personal},{cell["ÉFVP faite ?"]}<>"Oui",OR({place}="",{place}="Québec",{place}="Inconnu"))', "Faire une ÉFVP si l'outil est nouveau. "),
        (f'AND({personal},{cell["Décide sans humain ?"]}="Oui",{cell["Personnes informées ?"]}<>"Oui")', "Informer les personnes touchées par la décision. "),
        (f'{cell["Personne responsable"]}=""', "Nommer une personne responsable. "),
    ]
    found = "&".join(f'IF({test},"{text}","")' for test, text in rules)
    return f'=IF({cell["Outil"]}="","",IF(LEN({found})=0,"{NOTHING}",TRIM({found})))'


def title(sheet: Worksheet, text: str, subtitle: str) -> None:
    sheet["A1"], sheet["A2"] = text, subtitle
    sheet["A1"].font = Font(size=18, bold=True, color=INK)
    sheet["A2"].font = Font(size=11, color="55524A")
    sheet.row_dimensions[1].height = 30
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation, sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = "landscape", 1, 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


def register(sheet: Worksheet, rows: int, examples: list[tuple]) -> None:
    sheet.row_dimensions[HEADER_ROW].height = 36
    for index, (name, width, choices) in enumerate(COLUMNS, 1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = width
        head = sheet.cell(HEADER_ROW, index, name)
        head.font, head.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=GREEN)
        head.alignment = Alignment(wrap_text=True, vertical="center")
        if choices:
            menu = DataValidation(type="list", formula1=f'"{",".join(choices)}"', allow_blank=True, showErrorMessage=True)
            menu.errorTitle, menu.error = "Réponse à choisir", "Choisissez une réponse dans la liste."
            sheet.add_data_validation(menu)
            menu.add(f"{letter}{HEADER_ROW + 1}:{letter}{HEADER_ROW + rows}")
    for offset in range(rows):
        row = HEADER_ROW + 1 + offset
        for index in range(1, len(COLUMNS) + 1):
            cell = sheet.cell(row, index)
            cell.border, cell.alignment = LINE, Alignment(wrap_text=True, vertical="top")
        if offset < len(examples):
            for index, value in enumerate(examples[offset], 1):
                sheet.cell(row, index, value)
            sheet[f"{COL['Prochaine révision']}{row}"] = date(2027, 4, 1)
            sheet.row_dimensions[row].height = 48
        sheet[f"{COL['Prochaine révision']}{row}"].number_format = "yyyy-mm-dd"
        sheet[f"{COL['À faire']}{row}"] = to_do(row)
    first, last, todo, status = HEADER_ROW + 1, HEADER_ROW + rows, COL["À faire"], COL["Statut"]
    sheet.conditional_formatting.add(f"{todo}{first}:{todo}{last}", FormulaRule(formula=[f'AND({todo}{first}<>"",{todo}{first}<>"{NOTHING}")'], fill=PatternFill("solid", bgColor=YELLOW)))
    sheet.conditional_formatting.add(f"{status}{first}:{status}{last}", FormulaRule(formula=[f'{status}{first}="Interdit"'], fill=PatternFill("solid", bgColor=RED)))
    sheet.freeze_panes = f"B{first}"
    sheet.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(COLUMNS))}{last}"
    sheet.print_title_rows = f"{HEADER_ROW}:{HEADER_ROW}"


GUIDE = [
    ("1. Demandez à chaque équipe", "Quels outils d'IA utilisez-vous, même de temps en temps ? Posez la question sans reproche : vous voulez la vraie liste."),
    ("2. Une ligne par usage", "Le même outil peut servir à deux choses, avec des données différentes. Faites alors deux lignes."),
    ("3. Suivez la colonne « À faire »", "Elle se remplit toute seule à partir de vos réponses. Commencez par les lignes jaunes."),
    ("4. Révisez aux trois mois", "Ajoutez les nouveaux outils, retirez ceux qui ne servent plus."),
]
WHY = [
    ("Personne responsable", "Quelqu'un doit pouvoir répondre pour chaque outil. L'entreprise a aussi un responsable de la protection des renseignements personnels.", "3.1"),
    ("À quoi il sert", "Un renseignement personnel sert à la fin pour laquelle il a été recueilli. Un autre usage demande souvent un consentement.", "12"),
    ("Où vont les données ?", "Avant d'envoyer un renseignement personnel hors du Québec, il faut évaluer les risques. L'Ontario compte comme hors du Québec.", "17"),
    ("Entente écrite ?", "Un fournisseur qui reçoit des renseignements personnels doit être lié par un contrat écrit qui les protège.", "18.3"),
    ("ÉFVP faite ?", "L'évaluation des facteurs relatifs à la vie privée est exigée pour acheter, développer ou refondre un système qui touche à des renseignements personnels.", "3.3"),
    ("Décide sans humain ?", "Si une décision est prise uniquement par un système, la personne doit le savoir et pouvoir parler à quelqu'un.", "12.1"),
]


def guide(sheet: Worksheet) -> None:
    title(sheet, "Registre des usages de l'IA", "Pour les PME du Québec. Gratuit : copiez-le, modifiez-le, partagez-le.")
    for letter, width in (("A", 34), ("B", 88), ("C", 12)):
        sheet.column_dimensions[letter].width = width
    row = 4
    for heading, lines in (("Comment le remplir", GUIDE), ("Pourquoi ces questions", WHY)):
        for index, text in enumerate((heading, "", "Article" if lines is WHY else ""), 1):
            cell = sheet.cell(row, index, text or None)
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=GREEN)
        row += 1
        for line in lines:
            for index, text in enumerate(line, 1):
                cell = sheet.cell(row, index, text)
                cell.font = Font(bold=index == 1, color=INK)
                cell.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
                cell.fill = PatternFill("solid", fgColor=CREAM)
            sheet.row_dimensions[row].height = 34
            row += 1
        row += 1
    sheet.cell(row, 1, "Bon à savoir").font = Font(bold=True)
    sheet.cell(row, 2, "La Loi 25 n'oblige pas à tenir un registre des usages de l'IA. Elle oblige à tenir un registre des incidents de confidentialité (article 3.8), qui est un autre document. Pour un cas précis, consultez un avocat.").alignment = Alignment(wrap_text=True, vertical="top")
    sheet.row_dimensions[row].height = 50
    for offset, (label, url) in enumerate((("Texte de la loi", LAW), ("Ce modèle", "https://openproxyai.com/fr/registre-ia")), 1):
        sheet.cell(row + offset, 1, label).font = Font(bold=True)
        link = sheet.cell(row + offset, 2, url)
        link.hyperlink, link.font = url, Font(color="1D5470", underline="single")


def main() -> None:
    book = Workbook()
    book.properties.creator, book.properties.title = "OpenProxyAI", "Registre des usages de l'IA"
    guide(book.active)
    book.active.title = "Mode d'emploi"
    main_sheet = book.create_sheet("Registre")
    title(main_sheet, "Registre des usages de l'IA", "Une ligne par usage. La colonne « À faire », à droite, se remplit toute seule.")
    register(main_sheet, ROWS, [])
    samples = book.create_sheet("Exemples")
    title(samples, "Trois exemples", "Pour voir à quoi ressemble une ligne remplie.")
    register(samples, len(EXAMPLES), EXAMPLES)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    book.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
