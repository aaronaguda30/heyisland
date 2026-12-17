"""Trigger rules: which sentences HeyIsland acts on. Pure Python, no audio, easy to test."""
import re

# "Hey Jarvis" is the ready-made openWakeWord model; "Hey Island" is matched from the transcript.
STRONG = re.compile(r"^(?:(?:hey|hay|hi|ok|okay|yo)\s+)?(?:jarvis|jervis|travis|charvis|island|hey island)\b[\s,.!?]*")
WEAK = re.compile(r"^(?:hey|hay|hei)\b[\s,.!?]*")
INTENT = re.compile(
    r"^(open|launch|start|close|quit|switch|go|play|pause|stop|resume|continue|next|previous|skip|"
    r"rewind|forward|volume|louder|quieter|mute|unmute|scroll|new tab|refresh|reload|full ?screen|"
    r"search|google|look up|download|youtube|show|set|turn|"
    r"what|what's|whats|who|who's|when|where|why|how|which|is|are|was|were|can|could|do|does|did|"
    r"will|should|tell|check|give|find|define|explain|convert|calculate|"
    r"summari[sz]e|fix|correct|make|rewrite|translate|reply|write|paste|send|remind|timer|cancel|clear|"
    r"note|take a note|remember|read|list|run|build|git|project|reload|edit|switch to|"
    r"locate|look for|copy|free|commit|review|restart|kill|tldr|message|text|\w+ mode)\b")
CHATTER = re.compile(r"\b(guys|everyone|everybody|welcome back|subscribe|what's up|whats up)\b")


def clean(text):
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


def original(text, cmd):
    """The command as it was said (capitals kept), for things like a message to send to your phone."""
    said = re.sub(r"\s+", " ", text.replace("’", "'")).strip()
    low = clean(text)
    i = low.rfind(cmd) if cmd else -1
    if i < 0 or len(said) != len(low):
        return cmd
    return said[i:i + len(cmd)]


def trigger(text, armed):
    """Return the command after the trigger, "" for a bare trigger, or None to ignore.
    armed: "strong" after "Hey Jarvis"/"Hey Island" (take anything), "weak" after a bare "hey"."""
    t = clean(text)
    m = STRONG.match(t)
    if m:
        return t[m.end():].strip(" ,.!?")
    m = WEAK.match(t)
    if m:
        rest = t[m.end():].strip(" ,.!?")
        if not rest:
            return ""
        if INTENT.match(rest) and not CHATTER.search(rest):
            return rest
        return None
    rest = t.strip(" ,.!?")
    if armed == "strong":
        return rest
    if armed == "weak" and INTENT.match(rest) and not CHATTER.search(rest):
        return rest
    return None
