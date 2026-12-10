"""Adapt code examples to the EXISTING structured interface; no new tools or strategy."""
import json
import re

from spatial_agent.llm import prompt_common as original


def example(tool,args,note='Example for one step (use your actual existing inputs):'):
    return note+'\n```json\n'+json.dumps({'tool':tool,'args':args},ensure_ascii=False)+'\n```'


def vlm_api_section():
    text=original.vlm_api_section()
    text=text.replace('→ `str` — ask a grounding VLM for pixel coordinates',
                      '→ `str` — ask a grounding VLM for normalized coordinates')
    text=text.replace('pixel coordinates of an object you can describe',
                      '0-1000 normalized coordinates of an object you can describe')
    text=re.sub(r'Convert to pixels:\n```.*?```',
        'Convert the observed numbers to pixels with the existing Geometry tool. '+
        example('tools.Geometry.normalized_to_pixel',{'coords':[500,500],
            'width':'InputImages[0].width','height':'InputImages[0].height'},
            'Illustrative numbers only; use coordinates actually returned for the target image:'),text,flags=re.S)
    text=text.split('### Pitfalls')[0].rstrip()
    return text+'\n\nUse the original JSON tool-call format; the system binds the result to result_<step>.'


def show_api_section(max_show_images_per_step=-1, max_show_images_per_session=250, num_videos=1):
    """Keep native display guidance and budgets, using the structured interface."""
    text=original.show_api_section(max_show_images_per_step, max_show_images_per_session, num_videos)
    variable='InputImages_1' if num_videos>1 else 'InputImages'
    text=text.replace(f'`show({variable}[idx])`',
        '`'+json.dumps({'tool':'show','args':{'image':variable+'[0]'}})+'`')
    text=text.replace('`show(recon.render_bev(masks=seg))`',
        '`'+json.dumps({'tool':'show','args':{'image':'result_0.render_bev(masks=result_1)'}})+'` '
        '(only when result_0 is an existing Reconstruction and result_1 is its aligned mask result)')
    text=text.replace('- **Matplotlib plots**: `plt.show()` is **auto-captured** — any figure is rendered and shown inline.',
        '- **Plots**: obtain a chart with `tools.Graph.plot`, then use a `show` JSON call on its existing result_<step>.')
    text=text.replace(f'`show({variable}[0], {variable}[15], {variable}[31])`',
        '`'+json.dumps({'tool':'show','args':{'images':[variable+'[0]',variable+'[15]',variable+'[31]']}})+'`')
    return text


def coordinate_system_section():
    text=original.coordinate_system_section()
    text=text.split('```python')[0].rstrip()
    text=text.replace('**ALWAYS use this quantitative method for direction questions. NEVER guess direction from 2D image appearance.**',
        'For 3D direction questions, use the reference camera/object frame and check quantitative evidence. Do not equate image motion with world motion.')
    text=text.replace('Given a target object\'s 3D position and the camera pose at the reference time:',
        'Use the documented Geometry methods and same-frame result attributes through JSON arguments. '
        'Camera-axis signs and the question\'s reference frame determine the interpretation. '
        'Do not emit numpy operations, matrix assignments, or invent an unlisted computation tool. '
        'If the exposed interface cannot perform a desired calculation, do not claim it was computed.')
    return text


def robust_computation_section():
    return '''## Robust Computation
- Check empty masks, missing values, non-finite coordinates and reconstruction quality before using a result.
- Compare relevant frames and check whether differences come from object motion, camera motion or noisy inputs.
- Use the documented Mask/Geometry methods. Small returned values are included in system feedback.
- Do not write numpy calls, print(), loops or del statements. No general Python execution tool is available in this interface.'''


def evidence_hierarchy_section():
    text=original.evidence_hierarchy_section()
    text=text.replace('For each step, print and verify:', 'For each step, inspect the returned values and verify:')
    text=text.replace('(`print()` the values)', '(read actual values in tool feedback)')
    text=text.replace('(Reconstruct, SAM3, code)', '(Reconstruct, SAM3, Geometry/Mask tools)')
    text=text.replace('**Logical reasoning** (code, math)', '**Logical reasoning** (observed values and their mathematical relationships)')
    return text


def return_answer_section():
    return ('## ReturnAnswer — Submit Your Final Answer\n\n'+
        example('ReturnAnswer',{'answer':'B'})+
        '\n\nThe answer may be a multiple-choice letter, integer, float or free-form string. '
        'One call submits the answer and terminates. Do not output ReturnAnswer(...) as Python.')


def tool_docs(text):
    """Keep source API/typing tables; replace executable snippets with valid single calls."""
    def replace_block(match):
        if match.group(1).strip() not in {'','python'}:
            return match.group(0)
        code=match.group(2)
        if 'ReturnAnswer(' in code:
            return example('ReturnAnswer',{'answer':'B'})
        if 'recon.frame_indices' in code and 'recon.num_frames' in code:
            return ('Attribute reference (recon means your actual Reconstruction result_N):\n'
                '- `recon.frame_indices`, `recon.num_frames`, `recon.metric_scale`.\n'
                '- `recon.depth[absolute_frame]`, `recon.extrinsics[absolute_frame]`, '
                '`recon.intrinsics[absolute_frame]`, `recon.points[absolute_frame]`.\n'
                '- Raw arrays `recon.extrinsics.camera_poses`, `recon.points.points`, '
                '`recon.points.confidence` instead use local batch positions.')
        if 'cam_pos' in code and 'cam_right' in code:
            return 'For the same-frame c2w pose: column 0 is camera right, column 1 down, column 2 forward, column 3 camera position. These are reference conventions, not a Python program to emit.'
        if 'recon.render_bev' in code:
            return example('show',{'image':'result_0.render_bev(masks=result_1, ref_frame=result_0.frame_indices[0])'},
                'Example only if result_0 is an existing Reconstruction and result_1 is an aligned existing PerFrameMask:')
        if 'seg = tools.SAM3.segment_image_by_text' in code and 'show(' not in code:
            return example('tools.SAM3.segment_image_by_text',{'image':'InputImages[0]','prompt':'car'})
        if 'normalized_to_pixel' in code:
            return example('tools.Geometry.normalized_to_pixel',{'coords':[500,500],
                'width':'InputImages[0].width','height':'InputImages[0].height'},
                'Illustrative coordinates only; use the actual observed normalized coordinates:')
        if 'seg.num_objects' in code:
            return ('Attribute reference (seg means your actual PerFrameMask result_N): '
                '`seg.frame_indices`, `seg.labels`, `seg.num_frames`, `seg.num_objects`. '
                '`seg.get_mask(frame=absolute_frame, object=0)` returns a 2D mask; '
                '`seg.get_centroid_3d(reconstruction, frame=absolute_frame, object=0)` returns a 3D point or None. '
                'Use these as allowed result-method argument expressions. `seg[absolute_frame]` uses original frame IDs; '
                '`seg.masks[local_position, object]` uses a local array position.\n'+
                example('show',{'image':'result_1.visualize(result_1.frame_indices[0])'},
                    'Example only if result_1 is your existing PerFrameMask:'))
        if 'for fi in seg.frame_indices' in code:
            return example('tools.Mask.area',{'mask':'result_1.get_mask(frame=result_1.frame_indices[0], object=0)'},
                'For an existing PerFrameMask result_1, check one selected object/frame per call; zero area means empty:')
        if 'show([img' in code:
            return example('show',{'images':['InputImages[5]','result_1.visualize(result_1.frame_indices[0])']},
                'Only if result_1 was obtained from InputImages[5], compare that same source image with its mask:')
        if 'centroid_3d =' in code:
            return 'For 3D measurements, pass the existing mask result method get_centroid_3d(...) as an argument to an appropriate documented Geometry call; its reconstruction must contain the same original frame.'
        if 'tools.Graph.plot' in code:
            return example('tools.Graph.plot',{'values':[1.2,1.5,1.8,2.1],'x_label':'Frame','y_label':'Distance (m)'},
                'Illustrative values only; use your observed sequence. In a later step, show the returned result_N:')
        if 'tools.Mask.centroid' in code:
            return example('tools.Mask.centroid',{'mask':'result_1.get_mask(frame=result_1.frame_indices[0], object=0)'},
                'For an existing PerFrameMask result_1, pass a 2D mask, not the full 4D masks batch:')
        if 'tools.Geometry.euclidean_distance' in code:
            return example('tools.Geometry.euclidean_distance',{
                'p1':'result_1.get_centroid_3d(result_0, frame=result_1.frame_indices[0], object=0)',
                'p2':'result_1.get_centroid_3d(result_0, frame=result_1.frame_indices[0], object=1)'},
                'Only if result_0 is an existing Reconstruction and result_1 contains both object masks at the same frame:')
        if 'tools.Draw.draw_bbox' in code:
            return example('tools.Draw.draw_bbox',{'image':'InputImages[0]','bboxes':[[10,20,100,120]],'colors':'red'},
                'Illustrative pixel box only; use observed coordinates. Show the returned result_N in a later step:')
        raise ValueError('Unreviewed executable tool documentation block: '+code[:100])
    text=re.sub(r'^```([^\n]*)\n(.*?)^```[ \t]*$',replace_block,text,flags=re.S|re.M)
    text=text.replace('Read the coordinate numbers from the VLM response and use them in your code.',
                      'Read the observed coordinate numbers and use them as JSON argument values.')
    text=text.replace('`fi = seg.frame_indices[0]; seg.get_mask(frame=fi, object=i)`',
                      '`seg.get_mask(frame=seg.frame_indices[0], object=i)`')
    text=text.replace('(point_3d, c2w, fx, fy, cx, cy)', '(point_3d, extrinsic_c2w, fx, fy, cx, cy)')
    text=text.replace('**Visual verification on non-empty masks** — \n',
                      '**Visual verification on non-empty masks** — show a mask overlay against its source image.\n')
    text=text.replace('Absolute frame index (from `recon.frame_indices`). Default 0 uses the first reconstructed frame.',
        'Original frame ID from `recon.frame_indices`. Default 0 uses the first frame if ID 0 is absent. Other unavailable IDs raise an error; never pass a local array position.')
    return text
