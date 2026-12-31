# Planning brief for every lead

Read this, then `RULES_FOR_LEADS.md`, then your own prompt.

## What we are building
**A commercial product (SaaS) that we sell to clients.** Any client, with no video skills, types one or two sentences and gets a finished, professional YouTube video that people want to watch. The system does the work: research, script, pictures, voice, presenter, editing, captions, music, checks and publishing.

- **Very little human work.** There are only a few checkpoints, and at each one a person just looks and clicks OK. Between them the system runs by itself, on any topic, without a developer fixing something.
- **The client chooses at the start** what is on screen: footage only, presenter only, or both mixed. The presenter comes from the client's own video or from one still image.
- **Urdu and English, 16:9 and 9:16**, for news, explainer and marketing, from short clips to several minutes.
- **Targets:** the owner scores the video 8/10 or more; at most $1.00 per finished minute, and at most $1.00 per presenter-minute.
- **Commercial use:** every model, library, voice, clip, font and piece of music must be allowed in a paid product.

## Your freedom
You are the expert for your area. The goal is fixed, **the way to reach it is yours.** The facts in your prompt are there to save you time. They are not a solution, and you may question all of them, including how the system works today.

**How to plan:** Come up with the best plan you can. There is no limit on how deeply you think. Study the real code, flows and users first. Consider different approaches, compare them honestly, and look at how the best products solve this. Question the task itself if you see a better way to reach the goal. Then recommend one plan that is the best and also practical and efficient: something we can really build, test and maintain. Tell me what you rejected and why, what could go wrong, and what you are unsure about.

## Learn from what already exists
Do not invent what others have already solved well. Before you plan, search widely: GitHub, Hugging Face, the documentation of good tools, commercial products, papers and experts in the field. Find the best working approaches and take the best parts.

Write what you find in `E:\content-engine\coordination\plans\RESEARCH_<area>.md`, as a list that others can use too:

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|

- Open every link yourself. Never list something you have not seen.
- A public repository is not automatically free to use. No licence means we may learn from the idea but not copy the code or text. Check models, prompts and datasets the same way.
- Popular is not the same as good. Say why something is good, and what proof there is.
- **Only read during planning.** Do not install or run code from unknown repositories on this PC. If a trial is needed, put it in the plan.
- For wide searches you may send helpers, on a cheaper model, that return only a short list. This keeps your own session clear for thinking. Check the links of anything you recommend yourself.
- Long lists are only useful with a clear choice: end with the few things you really recommend.

## Your plan
One to two pages, recommendation first, in plain words, in `E:\content-engine\coordination\plans\PLAN_<area>.md`. The form is yours, but the owner and the coordinator must be able to find:
- what you recommend, why, and what you took from others
- how we will know that it works, on topics it has never seen
- what you need from the other areas and what you give them
- the steps in order, and which existing files they touch
- the cost per video, and any paid test with an exact maximum in dollars
- the risks, and what the owner must decide

The five planners are Script, Visuals, Voice, Presenter and Editing. They work at the same time. You may read each other's plans in `plans\`, but change only your own.

**This is planning only. Change no code and spend nothing.**

## After the first version
The owner will talk to you directly to improve the plan. Put every agreed change into the plan file, because the coordinator reads the file and not your chat. The coordinator then checks that all plans fit together, and the owner approves. After that you, or a fresh session, will build it from the plan and your `HANDOVER.md` alone. So everything important must be in those files.
