"""B7: OMML của Word -> LaTeX, không chỉ lấy phần chữ."""
import xml.etree.ElementTree as ET

from kb.importers import omml_to_latex

NS = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" ' \
     'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _math(inner: str) -> ET.Element:
    return ET.fromstring(f"<m:oMath {NS}>{inner}</m:oMath>")


def _r(text: str) -> str:
    return f"<m:r><m:t>{text}</m:t></m:r>"


def _e(inner: str) -> str:
    return f"<m:e>{inner}</m:e>"


def test_fraction_bar_and_linear():
    frac = _math(f"<m:f><m:num>{_r('1')}</m:num><m:den>{_r('2')}</m:den></m:f>")
    assert omml_to_latex(frac) == (r"\frac{1}{2}", [])


def test_fraction_linear_type():
    frac = _math(
        "<m:f><m:fPr><m:type m:val=\"lin\"/></m:fPr>"
        f"<m:num>{_r('a')}</m:num><m:den>{_r('b')}</m:den></m:f>"
    )
    assert omml_to_latex(frac) == ("a/b", [])


def test_sub_sup_and_subsup():
    sub = _math(f"<m:sSub>{_e(_r('x'))}<m:sub>{_r('1')}</m:sub></m:sSub>")
    assert omml_to_latex(sub)[0] == "x_{1}"
    sup = _math(f"<m:sSup>{_e(_r('x'))}<m:sup>{_r('2')}</m:sup></m:sSup>")
    assert omml_to_latex(sup)[0] == "x^{2}"
    both = _math(
        f"<m:sSubSup>{_e(_r('x'))}<m:sub>{_r('1')}</m:sub><m:sup>{_r('2')}</m:sup></m:sSubSup>"
    )
    assert omml_to_latex(both)[0] == "x_{1}^{2}"


def test_radical_with_and_without_degree():
    root = _math(f"<m:rad><m:radPr><m:degHide m:val=\"1\"/></m:radPr><m:deg/><m:e>{_r('x')}</m:e></m:rad>")
    assert omml_to_latex(root)[0] == r"\sqrt{x}"
    cube = _math(f"<m:rad><m:deg>{_r('3')}</m:deg><m:e>{_r('x')}</m:e></m:rad>")
    assert omml_to_latex(cube)[0] == r"\sqrt[3]{x}"


def test_nary_sum_with_limits():
    nary = _math(
        "<m:nary><m:naryPr><m:chr m:val=\"∑\"/></m:naryPr>"
        f"<m:sub>{_r('i=0')}</m:sub><m:sup>{_r('n')}</m:sup><m:e>{_r('a')}</m:e></m:nary>"
    )
    assert omml_to_latex(nary)[0] == r"\sum_{i=0}^{n} a"


def test_delimiter_function_accent():
    delim = _math(
        "<m:d><m:dPr><m:begChr m:val=\"[\"/><m:endChr m:val=\"]\"/><m:sepChr m:val=\"|\"/></m:dPr>"
        f"{_e(_r('a'))}{_e(_r('b'))}</m:d>"
    )
    assert omml_to_latex(delim)[0] == r"\left[ a | b \right]"
    func = _math(f"<m:func><m:fName>{_r('sin')}</m:fName>{_e(_r('x'))}</m:func>")
    assert omml_to_latex(func)[0] == r"\operatorname{sin} x"
    acc = _math(f"<m:acc><m:accPr><m:chr m:val=\"⃗\"/></m:accPr>{_e(_r('v'))}</m:acc>")
    assert omml_to_latex(acc)[0] == r"\vec{v}"


def test_matrix_and_equation_array():
    matrix = _math(
        "<m:m><m:mr>" + _e(_r("a")) + _e(_r("b")) + "</m:mr>"
        "<m:mr>" + _e(_r("c")) + _e(_r("d")) + "</m:mr></m:m>"
    )
    assert omml_to_latex(matrix)[0] == r"\begin{matrix} a & b \\ c & d \end{matrix}"
    array = _math("<m:eqArr>" + _e(_r("a")) + _e(_r("b")) + "</m:eqArr>")
    assert omml_to_latex(array)[0] == r"\begin{aligned} a \\ b \end{aligned}"


def test_unsupported_tag_is_marked_not_guessed():
    latex, missing = omml_to_latex(_math(f"<m:box>{_e(_r('x'))}</m:box>"))
    assert "⟦omml:box⟧" in latex
    assert missing == ["box"]


def test_mixed_formula_qe():
    # q_e = (C_0 - C_e)/m × V
    formula = _math(
        f"<m:sSub>{_e(_r('q'))}<m:sub>{_r('e')}</m:sub></m:sSub>"
        + _r("=")
        + "<m:f><m:num>"
        + _r("(")
        + f"<m:sSub>{_e(_r('C'))}<m:sub>{_r('0')}</m:sub></m:sSub>"
        + _r("-")
        + f"<m:sSub>{_e(_r('C'))}<m:sub>{_r('e')}</m:sub></m:sSub>"
        + _r(")")
        + "</m:num><m:den>" + _r("m") + "</m:den></m:f>"
        + _r("×")
        + _r("V")
    )
    latex, missing = omml_to_latex(formula)
    assert missing == []
    assert r"q_{e}=" in latex
    assert r"\frac{(C_{0}-C_{e})}{m}" in latex
    assert latex.endswith("×V")
