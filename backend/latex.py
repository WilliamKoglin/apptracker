"""Generate Jake's Resume project markup from user-supplied project text."""

ESCAPES = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
    "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}


def escape_latex(text):
    return "".join(ESCAPES.get(char, char) for char in text)


def project_section(projects):
    lines = [r"\section{Projects}", r"\resumeSubHeadingListStart"]
    for project in projects:
        name = escape_latex(project["name"])
        stack = escape_latex(project["techstack"])
        start = escape_latex(project["start"])
        end = escape_latex(project["end"])
        dates = f"{start} -- {end}" if end else f"{start} -- Present"
        lines.extend([
            "", r"    \resumeProjectHeading",
            "      {" + r"\textbf{" + name + r"} $|$ \emph{" + stack + "}}",
            "      {" + dates + "}", r"      \resumeItemListStart",
        ])
        for bullet in project["bullets"]:
            text = bullet if project.get("latex_bullets") else escape_latex(bullet)
            lines.append("        " + r"\resumeItem{" + text + "}")
        lines.append(r"      \resumeItemListEnd")
    lines.extend(["", r"\resumeSubHeadingListEnd"])
    return "\n".join(lines) + "\n"
