import json
def shot(n, words, size='medium'):
    return {"scene_id": f"scene_{n}", "main_subject": "thing", "sentence": words, "context": "daily life",
            "shot_size": size, "exclude_terms": [], "visual_query": "thing", "visual_queries": ["thing"]}
def idea(n, see, *searches, wrong="", subject=False, local=""):
    return {"id": f"scene_{n}", "see": see, "wrong": wrong, "searches": list(searches), "shows_subject": subject, "local": local}

AI = json.load(open('ai_scenes.json', encoding='utf-8'))
old = {s['id']: s for s in json.load(open('ai_direct_old.json', encoding='utf-8'))['shots']}
new = {s['id']: s for s in [
    idea(1, "An analyst reads automatic charts on several computer screens.", "data analysis", "stock chart", "computer screen", subject=True),
    idea(2, "A doctor studies a brain scan on a computer screen.", "medical scan", "mri", "doctor computer", subject=True),
    idea(6, "A student builds and programs a small robot in class.", "robotics", "student computer", "computer classroom", subject=True),
    idea(8, "A young professional talks with an assistant on a phone.", "smartphone app", "smartphone user", "young professional", subject=True),
    idea(13, "Program code runs over the screen of a developer.", "programming code", "software developer", "server room", subject=True),
    idea(16, "People meet a robot in a public place.", "robot", "humanoid", "community meeting", subject=True),
]}
AI_EDITOR = {"world": "Present-day working people in ordinary offices, clinics, schools and community settings; natural daylight, calm documentary mood.",
  "anywhere": ["office worker", "classroom", "community meeting"],
  "subject": {"see": "software and robots at work: code and data on screens, server rooms, robot arms, a chat assistant on a phone",
              "searches": ["artificial intelligence", "robot", "server room", "programming code", "robotic arm", "data analysis"],
              "symbols": ["artificial intelligence", "neural network"]},
  "shots": [new.get(k, {**old[k], "shows_subject": False}) for k in old]}

BEES = [shot(i + 1, t) for i, t in enumerate([
  "A single jar of honey is the work of thousands of bees.",
  "It begins in the morning, when a worker bee leaves the hive and looks for flowers.",
  "With her long tongue she drinks the nectar and keeps it in a second stomach.",
  "Back home she passes it from mouth to mouth to the younger bees.",
  "They spread it in the cells of the comb and fan it with their wings until it is thick.",
  "Then every cell is closed with a lid of wax.",
  "The beekeeper takes only what the bees do not need for the winter.",
  "So the next time you put honey in your tea, think of the miles behind it."])]
BEES_EDITOR = {"world": "present day, gardens, meadows and beehives, soft natural daylight, calm", "anywhere": ["meadow flowers", "beehive", "garden"],
  "subject": {"see": "bees on flowers and on honeycomb, a beehive, a beekeeper lifting a frame",
              "searches": ["honey bee", "beehive", "honeycomb", "beekeeper", "bee flower", "honey"], "symbols": ["bee animation", "honey drop"]},
  "shots": [
   idea(1, "Honey runs slowly from a spoon into a jar.", "honey jar", "honey", "honeycomb", subject=True),
   idea(2, "A bee flies from the hive to a flower.", "bee flying", "bee flower", "beehive", subject=True),
   idea(3, "A bee drinks from a flower, seen from very near.", "bee flower", "honey bee", "bee flying", subject=True),
   idea(4, "Many bees close together inside the hive.", "beehive", "honey bee", "honeycomb", subject=True),
   idea(5, "Bees work on the open cells of a comb.", "honeycomb", "beehive", "honey bee", subject=True),
   idea(6, "Closed cells of a honeycomb.", "honeycomb", "beehive", "beekeeper", subject=True),
   idea(7, "A beekeeper lifts a frame out of the hive.", "beekeeper", "beehive", "honeycomb", subject=True),
   idea(8, "Somebody stirs honey into a cup of tea.", "tea honey", "cup tea", "honey", subject=True)]}

PRICES = [shot(i + 1, t) for i, t in enumerate([
  "Why does the same shopping bag cost more every month?",
  "When the price of oil goes up, every truck that carries food costs more to drive.",
  "Farmers pay more for fertiliser and for water.",
  "At the same time more money goes round, and each note buys a little less.",
  "Shopkeepers then change their price tags, and nobody wants to be the last.",
  "Families feel it first at the kitchen table.",
  "Wages follow slowly, often many months later.",
  "The central bank can raise interest rates, so that people borrow and spend less."])]
PRICES_EDITOR = {"world": "present day, markets, streets, fields and family homes, natural daylight, calm", "anywhere": ["market", "city street", "family home"],
  "subject": {"see": "people paying at a market or a shop, money counted by hand, shopping baskets, price tags",
              "searches": ["grocery shopping", "counting money", "market vegetables", "supermarket", "banknotes"],
              "symbols": ["inflation", "money growth"]},
  "shots": [
   idea(1, "A shopper puts food into a basket in a shop.", "grocery shopping", "supermarket", "market vegetables", subject=True, local="pakistan market"),
   idea(2, "A loaded truck drives on a country road.", "truck road", "gas station"),
   idea(3, "A farmer works in a green field.", "farmer field", local="pakistan farmer"),
   idea(4, "Hands count bank notes.", "counting money", "banknotes", subject=True),
   idea(5, "A shopkeeper serves a customer at a market stall.", "market vegetables", "supermarket", "grocery shopping", subject=True, local="pakistan market"),
   idea(6, "A family eats together at a simple table.", "family dinner"),
   idea(7, "Workers on their way to work in the morning.", "commuters", "construction worker"),
   idea(8, "A large bank building in a city.", "bank building", "counting money")]}
TOPICS = {
 "ai": ("the impact of AI on society", "Pakistan", AI, AI_EDITOR, "16:9"),
 "bees": ("how bees make honey", "", BEES, BEES_EDITOR, "9:16"),
 "prices": ("why prices rise", "Pakistan", PRICES, PRICES_EDITOR, "16:9"),
}
