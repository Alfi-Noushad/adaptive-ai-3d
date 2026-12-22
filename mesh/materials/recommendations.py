MATERIAL_LIBRARY = {
    "Wood": {
        "description": "Warm, non-metallic surface with visible natural grain.",
        "base_color": "#8B5A2B",
        "metallic": 0.0,
        "roughness": 0.76,
        "transmission": 0.0,
    },
    "Plastic": {
        "description": "Versatile manufactured surface available from matte to glossy.",
        "base_color": "#C7CDD2",
        "metallic": 0.0,
        "roughness": 0.38,
        "transmission": 0.0,
    },
    "Metal": {
        "description": "Reflective hard surface suitable for frames and hardware.",
        "base_color": "#AEB5BC",
        "metallic": 1.0,
        "roughness": 0.32,
        "transmission": 0.0,
    },
    "Glass": {
        "description": "Smooth transparent surface for glazing and displays.",
        "base_color": "#D6EDF2",
        "metallic": 0.0,
        "roughness": 0.05,
        "transmission": 0.9,
    },
    "Marble": {
        "description": "Polished non-metallic stone with subtle veining.",
        "base_color": "#E7E1D8",
        "metallic": 0.0,
        "roughness": 0.24,
        "transmission": 0.0,
    },
    "Stone": {
        "description": "Dense mineral surface with a natural, varied finish.",
        "base_color": "#88857F",
        "metallic": 0.0,
        "roughness": 0.82,
        "transmission": 0.0,
    },
    "Fabric": {
        "description": "Soft woven surface with a broad, low-gloss response.",
        "base_color": "#777A80",
        "metallic": 0.0,
        "roughness": 0.92,
        "transmission": 0.0,
    },
    "Leather": {
        "description": "Flexible hide-like surface with a soft sheen.",
        "base_color": "#68452F",
        "metallic": 0.0,
        "roughness": 0.62,
        "transmission": 0.0,
    },
    "Carbon Fiber": {
        "description": "Dark composite surface with a subtle directional sheen.",
        "base_color": "#30343B",
        "metallic": 0.25,
        "roughness": 0.28,
        "transmission": 0.0,
    },
    "Concrete": {
        "description": "Matte cementitious surface with a muted, granular appearance.",
        "base_color": "#96938D",
        "metallic": 0.0,
        "roughness": 0.94,
        "transmission": 0.0,
    },
}


MATERIAL_RECOMMENDATIONS = {
    "chair": [
        {
            "material": "Wood",
            "finish": "Natural satin",
            "reason": "A visible wood grain suits a furniture frame and reads well in close views.",
        },
        {
            "material": "Plastic",
            "finish": "Matte",
            "reason": "Matte plastic suits a lightweight molded seat or shell.",
        },
        {
            "material": "Leather",
            "finish": "Soft matte",
            "reason": "Soft matte leather is suitable for a padded seat or premium upholstery.",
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
            "material": "Marble",
            "finish": "Honed",
            "reason": "Honed marble gives a tabletop a subtle, low-gloss veined surface.",
        },
        {
            "material": "Concrete",
            "finish": "Smooth matte",
            "reason": "Smooth matte concrete suits a substantial tabletop or pedestal base.",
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
    used_default = category not in MATERIAL_RECOMMENDATIONS
    category_recommendations = MATERIAL_RECOMMENDATIONS.get(
        category, MATERIAL_RECOMMENDATIONS["object"]
    )
    return [
        {
            "object_category": category,
            "rank": rank,
            **recommendation,
            "properties": MATERIAL_LIBRARY[recommendation["material"]],
            "used_default": used_default,
        }
        for rank, recommendation in enumerate(category_recommendations, start=1)
    ]
