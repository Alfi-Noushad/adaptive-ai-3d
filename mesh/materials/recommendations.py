MATERIAL_RECOMMENDATIONS = {
    "chair": [
        {
            "material": "Wood",
            "finish": "Natural satin",
            "reason": "A visible wood grain suits a furniture frame and reads well in close views.",
        },
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "A brushed metal finish suits a modern frame and emphasizes structural details.",
        },
        {
            "material": "Fabric",
            "finish": "Woven",
            "reason": "A woven fabric surface is appropriate for a soft upholstered seat or back.",
        },
    ],
    "laptop": [
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "Brushed metal gives the outer case a restrained, precise appearance.",
        },
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic suits bezels, keys, and lower-cost case details.",
        },
        {
            "material": "Glass",
            "finish": "Glossy",
            "reason": "Glossy glass is appropriate for the display surface.",
        },
    ],
    "phone": [
        {
            "material": "Glass",
            "finish": "Glossy",
            "reason": "Glossy glass suits the display and a reflective rear panel.",
        },
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "A brushed metal frame creates a clear edge around the device.",
        },
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic is a practical option for a lightweight back or case.",
        },
    ],
    "water bottle": [
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "Brushed metal gives a durable, reusable bottle a familiar finish.",
        },
        {
            "material": "Plastic",
            "finish": "Translucent",
            "reason": "Translucent plastic communicates a lightweight bottle body.",
        },
        {
            "material": "Glass",
            "finish": "Clear",
            "reason": "Clear glass suits a rigid bottle and makes its contents visible.",
        },
    ],
    "table": [
        {
            "material": "Wood",
            "finish": "Natural matte",
            "reason": "A matte wood grain works well across a broad tabletop surface.",
        },
        {
            "material": "Stone",
            "finish": "Honed",
            "reason": "Honed stone gives a solid tabletop a subtle, low-gloss appearance.",
        },
        {
            "material": "Metal",
            "finish": "Powder-coated",
            "reason": "Powder-coated metal suits thin legs and modern frame details.",
        },
    ],
    "keyboard": [
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic is suitable for keys and a non-reflective case.",
        },
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "A brushed metal plate can emphasize a sturdy keyboard chassis.",
        },
        {
            "material": "Carbon Fiber",
            "finish": "Satin",
            "reason": "A satin carbon-fiber surface suits a lightweight performance-oriented case.",
        },
    ],
    "mouse": [
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic is a practical, low-glare surface for the main shell.",
        },
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "Brushed metal adds a premium accent to a scroll wheel or outer shell.",
        },
        {
            "material": "Carbon Fiber",
            "finish": "Satin",
            "reason": "A satin carbon-fiber surface suggests a lightweight performance design.",
        },
    ],
    "cat": [
        {
            "material": "Fabric",
            "finish": "Soft, low-gloss",
            "reason": "A soft fabric-like surface works for a stylized, plush animal model.",
        },
        {
            "material": "Leather",
            "finish": "Smooth matte",
            "reason": "A smooth matte surface can define a stylized sculptural animal form.",
        },
        {
            "material": "Stone",
            "finish": "Polished",
            "reason": "Polished stone suits a decorative cat figurine or statue.",
        },
    ],
    "backpack": [
        {
            "material": "Fabric",
            "finish": "Woven",
            "reason": "A woven fabric surface suits the flexible body and straps.",
        },
        {
            "material": "Leather",
            "finish": "Natural matte",
            "reason": "Matte leather is suitable for a structured body or reinforced trim.",
        },
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic works well for buckles and molded hardware.",
        },
    ],
    "book": [
        {
            "material": "Leather",
            "finish": "Embossed matte",
            "reason": "Embossed matte leather suits a durable, bound cover.",
        },
        {
            "material": "Fabric",
            "finish": "Woven",
            "reason": "Woven fabric is appropriate for a clothbound cover.",
        },
        {
            "material": "Plastic",
            "finish": "Glossy",
            "reason": "A glossy plastic finish suits a laminated or protected cover.",
        },
    ],
    "object": [
        {
            "material": "Wood",
            "finish": "Natural satin",
            "reason": "Wood is a versatile option for a warm, non-reflective appearance.",
        },
        {
            "material": "Metal",
            "finish": "Brushed",
            "reason": "Brushed metal provides a neutral, clearly readable hard-surface finish.",
        },
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic is a flexible choice for lightweight manufactured objects.",
        },
    ],
}


def normalize_object_category(object_category: str) -> str:
    return " ".join(object_category.casefold().split())


def get_material_recommendations(object_category: str) -> list[dict]:
    category = normalize_object_category(object_category)
    return [
        {"rank": rank, **recommendation}
        for rank, recommendation in enumerate(
            MATERIAL_RECOMMENDATIONS[category], start=1
        )
    ]
