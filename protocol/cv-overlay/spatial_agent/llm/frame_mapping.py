"""One mapping convention for displayed key frames and kernel frame references."""
import operator


FRAME_INDEX_RULES = '''Key-frame numbers (#1, #2, ...) are display positions, starting at 1.
InputImages[i] (or InputImages_N[i]) uses a zero-based position in the sampled input list.
The original video frame number is InputImages[i].frame_index; it may differ from i.
Use the mapping beside each image. Do not use a key-frame number as a list index.
PerFrameMask/Depth/Extrinsics objects use ORIGINAL frame numbers in obj[frame] and frame=.
Their raw batch arrays (e.g. camera_poses, masks) use LOCAL positions in the returned batch.
Time.frame_to_seconds/seconds_to_frame converts ORIGINAL video frame numbers, not sampled-list positions.'''


def select_key_frame_indices(length, budget):
    count = min(length, budget)
    if count <= 0:
        return []
    if count == 1:
        return [0]
    return [round(i*(length-1)/(count-1)) for i in range(count)]


def grouped_key_frames(groups, frame_indices_groups, budget):
    """Yield the clip number, sampled position and original frame in display order."""
    if frame_indices_groups and len(frame_indices_groups) != len(groups):
        raise ValueError('Each clip needs its own frame mapping')
    for video, group in enumerate(groups, 1):
        original = frame_indices_groups[video - 1] if frame_indices_groups else None
        if original and len(original) != len(group):
            raise ValueError('Clip frames and original frame indices must align')
        for pos in select_key_frame_indices(len(group), budget):
            yield video, pos, original[pos] if original else pos


def key_frame_labels(frame_indices, list_indices, video_indices=None):
    frames = list(frame_indices or [])
    positions = list(list_indices or [])
    videos = list(video_indices) if video_indices else [0]*len(frames)
    if not (len(frames)==len(positions)==len(videos)):
        raise ValueError('Key-frame numbers, sampled-list indices and video indices must align')
    labels=[]
    for index,(frame,position,video) in enumerate(zip(frames,positions,videos),1):
        frame,position,video = operator.index(frame),operator.index(position),operator.index(video)
        if min(frame,position,video)<0:
            raise ValueError('Frame mappings require nonnegative indices')
        variable = f'InputImages_{video}' if video else 'InputImages'
        labels.append(f'Key frame #{index}: {variable}[{position}]; original video frame {frame}')
    return labels


def query_image_label(value, position):
    from spatial_agent.kernel_types.frame_image import FrameImage
    if isinstance(value, FrameImage):
        source = value.input_reference or 'input frame'
        return f'Query image #{position}: {source}; original video frame {value.frame_index}'
    return f'Query image #{position}: image or visualization; original frame number not specified'
