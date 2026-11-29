"""FFmpeg audio filters for explicit video segment extensions."""
def audio_filters(stream, segments):
    # Keep original audio continuous and pitch-preserving. Normalize to
    # video-relative zero, padding missing tail before splitting.
    duration = segments[-1][1] / 1000
    names = [f"s{i}" for i in range(len(segments))]
    filters = [f"[0:{stream}]aresample=48000:async=1:first_pts=0,"
               f"aformat=channel_layouts=stereo,apad,atrim=duration={duration:.6f}[base]"]
    if len(names) > 1:
        filters.append("[base]asplit=" + str(len(names)) + "".join(f"[{n}]" for n in names))
    else:
        names = ["base"]
    outputs = []
    for i, ((a,b,d), name) in enumerate(zip(segments,names)):
        chain = f"[{name}]atrim=start={a/1000:.6f}:end={b/1000:.6f},asetpts=PTS-STARTPTS"
        tempo = (b-a)/d
        while tempo < .5:
            chain += ",atempo=0.5"
            tempo *= 2
        if tempo != 1:
            chain += f",atempo={tempo:.12f}"
        chain += f",apad,atrim=duration={d/1000:.6f}[part{i}]"
        filters.append(chain)
        outputs.append(f"[part{i}]")
    filters.append("".join(outputs)+f"concat=n={len(outputs)}:v=0:a=1[retimed]")
    return filters
