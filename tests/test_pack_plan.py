from __future__ import annotations

from kb.pdf2md.pack_plan import PageCost, estimate_profile, plan_packs

PACK_CFG = {
    "max_pages_dense": 25,
    "max_pages_sparse": 8,
    "max_input_tokens": 160000,
    "max_output_tokens": 60000,
    "max_payload_mb": 12,
    "output_tokens_per_page": 2600,
    "scan_output_tokens_per_page": 1600,
    "image_tokens_per_page_1536": 1300,
    "est_bytes_per_page": 260000,
}


def dense(page, **kw):
    return PageCost(page=page, image_tokens=1300, text_tokens=0, output_tokens=2600, bytes=260000, **kw)


def sparse(page):
    return PageCost(page=page, image_tokens=1300, text_tokens=0, output_tokens=1600, bytes=260000, sparse=True)


def test_dense_pack_cap():
    packs = plan_packs([dense(i) for i in range(1, 27)], PACK_CFG)
    # 25 trang là trần mềm; ngân sách output 60k/2600 = 23 trang là trần cứng.
    assert [len(p.pages) for p in packs] == [23, 3]


def test_sparse_pack_cap():
    packs = plan_packs([sparse(i) for i in range(1, 10)], PACK_CFG)
    assert [len(p.pages) for p in packs] == [8, 1]


def test_input_token_limit():
    costs = [PageCost(page=i, image_tokens=100000, text_tokens=0, output_tokens=100, bytes=1000) for i in range(1, 4)]
    packs = plan_packs(costs, PACK_CFG)
    assert len(packs) == 3


def test_output_token_limit():
    costs = [PageCost(page=i, image_tokens=100, text_tokens=0, output_tokens=40000, bytes=1000) for i in range(1, 3)]
    packs = plan_packs(costs, PACK_CFG)
    assert len(packs) == 2


def test_pack_summary_fields():
    packs = plan_packs([dense(1)], PACK_CFG)
    item = packs[0].as_dict()
    assert item["count"] == 1
    assert item["input_tokens"] == 1300
    assert item["output_tokens"] == 2600


def fake_profile():
    pages = []
    for i in range(1, 11):
        pages.append({"page": i, "class": "IMAGE_ONLY", "big": 1})
    for i in range(11, 61):
        pages.append({"page": i, "class": "MATH", "big": 0})
    for i in range(61, 101):
        pages.append({"page": i, "class": "TEXT", "big": 0})
    return {
        "page_count": 100,
        "sampled_pages": 100,
        "pages": pages,
        "outline": {"count": 10, "levels": {"2": 2, "3": 0}},
        "fonts": {"unique": 10},
    }


def test_estimate_hybrid():
    profile = fake_profile()
    pipeline = {
        "pack": PACK_CFG,
        "estimate": {
            "formula_page_fraction": 0.25,
            "formula_crops_per_page": 2,
            "formula_crops_per_request": 6,
            "figure_batch": 8,
            "fontmap_requests": 10,
            "qa_pages_per_request": 200,
            "summary_requests_per_chapter": 1,
            "summary_sections_per_request": 10,
        },
    }
    plan = estimate_profile(profile, pipeline, mode="hybrid")
    assert plan["breakdown"] == {
        "scan_packs": 2,
        "formula_requests": 5,
        "figure_requests": 0,
        "fontmap": 10,
        "structure": 0,
        "summaries": 2,
        "qa_sample": 1,
    }
    assert plan["requests"] == 20


def test_estimate_eager_figures():
    profile = fake_profile()
    pipeline = {"pack": PACK_CFG, "estimate": {"figure_batch": 8, "fontmap_requests": 0}}
    plan = estimate_profile(profile, pipeline, mode="hybrid", eager_figures=True)
    # 10 trang IMAGE_ONLY, mỗi trang big=1 -> ceil(10/8)=2
    assert plan["breakdown"]["figure_requests"] == 2


def test_estimate_cloud_all_and_local():
    profile = fake_profile()
    pipeline = {"pack": PACK_CFG, "estimate": {"summary_requests_per_chapter": 1}}
    cloud = estimate_profile(profile, pipeline, mode="cloud-all")
    assert cloud["requests"] > 0
    local = estimate_profile(profile, pipeline, mode="local-only")
    assert local["requests"] == 0
