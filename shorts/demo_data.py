"""Contenu factice utilisé par --dry-run (aucun appel réseau, aucune clé requise)."""

DEMO_ANGLE = {
    "topic": "Pourquoi ton assistant IA répond à côté",
    "angle": "Trois erreurs de consigne qui ruinent les réponses d'un assistant IA, et le correctif simple pour chacune.",
    "hook": "Ton IA te répond n'importe quoi ?",
    "why_viral": "Frustration universelle, bénéfice immédiat, format liste courte.",
    "key_facts": [
        "Une consigne trop chargée dégrade la qualité de la réponse.",
        "Donner du contexte (qui, quoi, pour qui) améliore la pertinence.",
        "Demander une amélioration de la première réponse donne souvent un meilleur résultat.",
    ],
    "verification_needed": [],
    "source_urls": [],
    "evergreen": True,
}

DEMO_SCRIPT = {
    "title": "3 erreurs qui rendent ton IA nulle (et comment les corriger)",
    "hook": "Ton IA te répond n'importe quoi ?",
    "scenes": [
        {"narration": "Ton IA te répond n'importe quoi ? Voici pourquoi.", "visual_query": "frustrated person laptop", "on_screen_text": "IA nulle ?"},
        {"narration": "Souvent, le problème, ce n'est pas l'outil. C'est ta consigne.", "visual_query": "typing keyboard closeup", "on_screen_text": "Ta consigne"},
        {"narration": "Première erreur : tu demandes trop de choses dans une seule phrase.", "visual_query": "messy desk papers", "on_screen_text": "Erreur 1"},
        {"narration": "Découpe ta demande en étapes. Une tâche, un résultat, puis tu passes à la suite.", "visual_query": "stairs steps climbing", "on_screen_text": "Étapes"},
        {"narration": "Deuxième erreur : tu ne donnes aucun contexte.", "visual_query": "foggy road driving", "on_screen_text": "Erreur 2"},
        {"narration": "Dis qui tu es, ce que tu veux, et pour qui tu écris. La différence est énorme.", "visual_query": "person writing notebook", "on_screen_text": "Contexte"},
        {"narration": "Troisième erreur : tu acceptes la première réponse sans la challenger.", "visual_query": "checklist pen", "on_screen_text": "Erreur 3"},
        {"narration": "Demande-lui d'améliorer sa propre réponse, ligne par ligne. Tu verras le niveau grimper.", "visual_query": "chart growth office", "on_screen_text": "Itère"},
        {"narration": "Applique ces trois réflexes dès aujourd'hui, et ton assistant va te surprendre en moins d'une minute.", "visual_query": "smiling person computer", "on_screen_text": "3 réflexes"},
        {"narration": "Abonne-toi pour d'autres astuces comme celle-là, et retrouve mon outil préféré en description.", "visual_query": "subscribe button phone", "on_screen_text": "Abonne-toi"},
    ],
    "description": "Ton assistant IA répond à côté ? Voici trois erreurs de consigne très courantes et comment les corriger en quelques secondes pour obtenir de meilleures réponses.",
    "tags": ["intelligence artificielle", "astuces IA", "productivité", "prompt", "assistant IA", "chatgpt", "claude", "tutoriel IA"],
    "hashtags": ["IA", "Productivité"],
}
