import json
from protocol.prepare import config, ids_for, MODES
from spatial_agent.config import SpatialAgentConfig


def test_paired_configs(tmp_path):
    omni = tmp_path/'Omni3D-Bench'
    omni.mkdir()
    examples = [{'question_index':i} for i in range(105)]
    (omni/'annotations.json').write_text(json.dumps({'questions':examples}))
    assert MODES==('notool','react','v3-lanes','v3-fixed')
    for bench in ('omni3d','osibench'):
        ids=ids_for(bench,tmp_path)
        assert len(set(ids))==100
        for mode in MODES:
            for seed in (42,43,44):
                path=tmp_path/'input.json'
                path.write_text(json.dumps(config(bench,mode,seed,ids)))
                cfg=SpatialAgentConfig()
                cfg.update_from_dataset_json(str(path))
                assert cfg.benchmark==bench and cfg.sample_ids==ids and cfg.decode_seed==seed
                assert cfg.executor_type=='react' and cfg.max_steps==30
                assert cfg.enable_planning==(mode!='notool')
                if mode.startswith('v3-'):
                    assert cfg.controller_mode=='memory_controller' and cfg.mac_variant==mode
                else:
                    assert cfg.controller_mode==mode
