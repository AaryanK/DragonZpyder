"""Reviewed authoring procedures and artifact requirement contracts."""

def test_authoring_skill_only_returns_reviewed_instructions():
    from agent_platform.file_skills import authoring_skill_tool
    skill=authoring_skill_tool()
    assert "real tables" in skill.invoke({"skill":"document"})
    assert "independently computed" in skill.invoke({"skill":"spreadsheet"})


def test_compound_authoring_requests_are_detected():
    from agent_platform.execution_contract import explicit_artifact_requirements
    prompt="Create and deliver a downloadable PDF named acceptance-1.pdf. Include a table."
    assert explicit_artifact_requirements(prompt)==[{"filename":"acceptance-1.pdf"}]


def test_inline_multi_document_obligations_and_missing_native_structure():
    from agent_platform.execution_contract import explicit_artifact_requirements, native_structure_evidence
    prompt=("Create and deliver all four files named pack-1.pdf, pack-1.docx, pack-1.xlsx and pack-1.pptx. "
            "Include a table in PDF/Word, numeric cells in Excel and two widescreen slides with a native chart in PowerPoint.")
    reqs=explicit_artifact_requirements(prompt)
    assert len(reqs)==4
    files=[{"filename":r["filename"],"id":str(i),"sha256":str(i)*64} for i,r in enumerate(reqs)]
    quality={"0":{"sha256":"0"*64,"structural_readback":True,"table_sections_requested":0},
             "1":{"sha256":"1"*64,"structural_readback":True,"tables":0},
             "3":{"sha256":"3"*64,"structural_readback":True,"slides":1,"charts":1,"widescreen":True}}
    result=native_structure_evidence(prompt,reqs,files,quality)
    assert {(x["output"],x["metric"]) for x in result["missing"]}=={
        ("pack-1.pdf","table_sections_requested"),("pack-1.docx","tables"),
        ("pack-1.pptx","slides"),("pack-1.pptx","charts"),("pack-1.pptx","widescreen")}
    # The whole slide obligation remains incomplete; a second incomplete
    # revision must not be used to combine passing metrics across drafts.
    other={"filename":"pack-1.pptx","id":"other","sha256":"a"*64}
    quality["other"]={"sha256":"a"*64,"structural_readback":True,"slides":2,"charts":0,"widescreen":True}
    assert native_structure_evidence(prompt,reqs,[*files,other],quality)["missing"]==result["missing"]
    quality["0"]["table_sections_requested"]=1
    quality["1"]["tables"]=1
    quality["3"]["slides"]=2
    assert native_structure_evidence(prompt,reqs,files,quality)["missing"]==[]
    assert explicit_artifact_requirements("Read the file named existing.pdf.")==[]


def test_native_text_output_relevance_is_scope_conservative():
    from agent_platform.execution_contract import explicit_artifact_requirements,native_output_tool_names
    for prompt in ("Create a text file containing hello", "Create a plain text file with hello", "Create a file named hello.txt", "Make a CSV file", "Make a simple file containing hello"):
        assert "create_text_artifact" in native_output_tool_names(explicit_artifact_requirements(prompt))
    assert explicit_artifact_requirements("Create a text file containing hello")==[{"format":"txt"}]
    for prompt in ("Hi", "Read an existing file named hello.txt", "Create a PDF", "Create a file in the repo named hello.txt", "Create no text file"):
        assert "create_text_artifact" not in native_output_tool_names(explicit_artifact_requirements(prompt))


def test_native_output_tool_relevance_is_bounded():
    from agent_platform.execution_contract import native_output_tool_names,explicit_artifact_requirements
    for prompt in ("Create a PDF", "Make a Word document", "Create an Excel workbook", "Make a PowerPoint presentation"):
        assert native_output_tool_names(explicit_artifact_requirements(prompt))=={"create_document_artifact"}
    assert native_output_tool_names(explicit_artifact_requirements("Create a CSV file and also create a PDF"))=={"create_text_artifact","create_document_artifact"}
    for prompt in ("Hi","Read an existing file named report.pdf","Create a file in the repo named report.pdf","Create a ZIP"):
        assert not native_output_tool_names(explicit_artifact_requirements(prompt))
