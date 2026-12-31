import json, sys
from datetime import datetime
D, W, C, O, T = "done", "working", "check", "owner", "todo"
L = dict(script="S", visuals="P", voice="V", editing="E", presenter="L", platform="M", coordinator="C", owner="R")
s, p, v, e, l, m, c, r = L
M = [
 (1, "A safe foundation", "Money is safe, and the known faults from December are repaired.", [
  ("1.1", "Money is safe", [
   (m, "One daily limit and one stop switch for all sessions", D), (m, "Honest approvals", D),
   (m, "Refused and interrupted payments are counted correctly", D), (m, "One voice price everywhere", D),
   (m, "Money that was really spent can never be given back by mistake", D), (r, "Start the spend record", D),
   (l, "Give back money that was counted but never spent", C, "Pull request 81")]),
  ("1.2", "The parts are repaired", [
   (v, "Six voice faults repaired: speed, word times, price", D), (v, "Numbers and dates spoken correctly, voice made in short parts", D),
   (s, "Fact check reads the sources and refuses invented offers", D), (s, "Test set with 120 planted sentences", D),
   (e, "Client clip at the exact second, any length", D), (e, "Free pace and new recipes instead of a fixed pattern", D),
   (e, "Designed text and caption looks on screen", D), (e, "Before and after test: the new editing won all three pairs", D),
   (e, "Captions for vertical videos made faster", D), (p, "Second clip library (Coverr) built, switched off", D),
   (r, "Judge the 35 picture examples", D), (p, "Picture test with four models", D, "Result: no model may approve clips alone"),
   (l, "New route for the speaking person, tested offline", D), (l, "A video never loses the person without a warning", D)])]),
 (2, "The first complete real video", "One sentence goes in, one finished video comes out.", [
  ("2.1", "Prepare the start", [
   (m, "One simple start command for you", W), (v, "One speaking speed everywhere", C, "Pull request 80"),
   (r, "Choose the topic of the first video", O, "Planned: news, Urdu, about 60 seconds, without a presenter")]),
  ("2.2", "Make the video", [
   (r, "Start the video and approve the script", T, "At most $1.00"), (r, "Look at the preview and approve it", T),
   (c, "Check the finished file: picture, sound, captions, cost", T), (r, "Give the video a score", T),
   (c, "Every fault it shows is repaired by the right agent", T)])]),
 (3, "Good enough for a client", "Every area reaches the quality of a paid video.", [
  ("3.1", "Scripts", [
   (s, "Scripts run through OpenRouter", W, "Needed before 14 January: the old model stops then"),
   (s, "New way of writing scripts is in the program, switched off", C, "Pull requests 59, 69, 73"),
   (s, "Test with planted errors", T, "At most $1.00"), (r, "Find a native Urdu reader for the scripts", O),
   (r, "Choose the writing model", T), (s, "Switch the new way of writing on", T), (s, "Remove the old script code", T)]),
  ("3.2", "Pictures", [
   (p, "Decide the new way after the picture test", W), (p, "Place, mood and picture ideas for every sentence", T),
   (p, "Search several libraries and the client's own clips", T), (r, "Get the free Coverr key", O),
   (p, "Real photos with gentle movement when no clip fits", T), (p, "Connect it, with a last look at the preview", T),
   (p, "Test on topics it has never seen", T, "Needs your yes for the money"), (p, "Remove the old picture code", T)]),
  ("3.3", "Voice", [
   (v, "Download the free listening models", T), (v, "The program listens to every recording and finds mistakes", T),
   (v, "Own word times, also for a client's recording", T), (r, "Say which ElevenLabs plan you have", O),
   (r, "Choose the final voice", T)]),
  ("3.4", "Editing", [
   (e, "AI director: choices and safety rules", W), (e, "AI director: name labels, key words, new list box", T),
   (e, "AI director: instructions and the call itself", T), (e, "AI director: connected, switched off", T),
   (e, "AI director: paid test and comparison", T, "Up to $1.00, needs your yes"), (e, "Music and sounds", T),
   (e, "Remember a client's last videos, so that they do not look alike", T), (e, "One free 20-minute test render", T)]),
  ("3.5", "Speaking person", [
   (r, "Names and signed permission for the lip test", O), (r, "A person for the photo test, with permission", O),
   (l, "Lip test: two models, you choose without names", T, "At most $2.42"), (l, "Photo test", T, "At most $2.30"),
   (l, "Connect the speaking person to the program", T), (l, "Automatic checks after the lips are made", T)])]),
 (4, "Videos without help", "The program makes good videos again and again, not just once.", [
  ("4.1", "Ready for many videos", [
   (m, "Cost limit that grows with the length of the video", T), (m, "Clean up the code", T),
   (c, "Find out what YouTube allows and pays for with AI videos", T)]),
  ("4.2", "Proof", [
   (c, "One full video for each kind: normal, own recording, speaking person", T), (c, "Three good videos in a row", T),
   (c, "20 videos, at least 18 finish without help", T), (c, "A real private YouTube upload with the AI label", T)])]),
 (5, "Private test with first clients", "A few invited clients use it.", [
  ("5.1", "Website and server", [
   (m, "The program runs on a server, not on this PC", T), (m, "Several clients at the same time, each with a limit", T),
   (m, "Simple website for clients", T), (l, "Permission screen and delete button for client faces", T),
   (l, "Company account for storing client faces", T)])]),
 (6, "Paid launch", "Clients pay and use it on their own.", [
  ("6.1", "Business", [
   (m, "Accounts and billing", T), (m, "Backups, alarms and support", T),
   (c, "Written answers on rights: voice, clips, music, models", T), (r, "Decide the start", T)])]),
]
n, out = {}, []
for i, t, g, sp in M:
    ss = []
    for sid, st, ts in sp:
        rows = []
        for a, text, status, *note in ts:
            n[a] = n.get(a, 0) + 1
            x = dict(id=f"{L[a]}{n[a]}", agent=a, text=text, status=status)
            if note: x["note"] = note[0]
            rows.append(x)
        ss.append(dict(id=sid, title=st, tasks=rows))
    out.append(dict(id=i, title=t, goal=g, sprints=ss))
stamp = datetime.now().strftime("%d %b, %H:%M")
json.dump(dict(updated=stamp, next={a: k + 1 for a, k in n.items()}, milestones=out,
  history=[dict(at=stamp, by="coordinator", text="put all agents' plans into one list")]), open(sys.argv[1], "x", encoding="utf-8"), indent=1, ensure_ascii=False)
print(n, sum(n.values()))
