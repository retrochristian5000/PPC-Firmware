#!/usr/bin/env python3
"""Check that generated FCode rules track tokenizer identity and contents."""

import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
XSL_URI = (ROOT / "config/xml/fcode.xsl").as_uri()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        wrapper = work / "fcode-test.xsl"
        wrapper.write_text(f"""
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
<xsl:import href="{XSL_URI}"/>
<xsl:output method="text"/>
<xsl:template name="resolve-condition"/>
<xsl:template name="get-dirname"><xsl:param name="path"/></xsl:template>
<xsl:template match="/"><xsl:apply-templates select="/" mode="fcode"/></xsl:template>
</xsl:stylesheet>
""")
        # rules.xml is resolved against the input document's base URI.
        document = (f'<build xml:base="{XSL_URI}">'
                    '<fcode source="sample.fs" name="sample.fc"/></build>')
        rules = subprocess.check_output(
            [os.environ.get("XSLTPROC", "xsltproc"), str(wrapper), "-"],
            input=document, text=True,
        )
        (work / "Makefile").write_text(
            "ODIR := .\nSRCDIR := .\nquiet-command = $(1)\n" + rules
        )
        (work / "sample.fs").write_text("sample\n")

        def tokenizer(name, output):
            tool = work / name
            tool.write_text("#!/bin/sh\n"
                            'test "$#" = 3 && test "$1" = -o || exit 1\n'
                            f'printf "%s\\n" {output} > "$2"\n'
                            'echo ran >> calls\n')
            tool.chmod(0o755)
            return tool

        def build(tool, expected, calls):
            subprocess.run(
                [os.environ.get("MAKE", "make"), "-s", "sample.fc",
                 f"TOKE={tool}"], cwd=work, check=True,
            )
            assert (work / "sample.fc").read_text().strip() == expected
            assert (work / "calls").read_text().count("ran\n") == calls

        first = tokenizer("toke-a", "first")
        second = tokenizer("toke-b", "second")
        os.utime(second, (1, 1))
        build(first, "first", 1)
        build(first, "first", 1)
        build(second, "second", 2)
        tokenizer("toke-b", "replacement")
        os.utime(second, (1, 1))
        build(second, "replacement", 3)
        build(second, "replacement", 3)


if __name__ == "__main__":
    main()
