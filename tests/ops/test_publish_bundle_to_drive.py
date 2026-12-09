"""The campaign ZIP reaches Google Drive only verified, and the cloud check reads the real schema."""
import json
import sqlite3
import zipfile

import pytest

from tools.colab import publish_bundle_to_drive as pub

IDENTITY = {'alias': 'iquitos_test', 'campaign_id': 'fresh_test'}


def _bundle(root, name, alias='iquitos_test', campaign_id='fresh_test'):
    folder = root/'outputs/colab_delivery'/IDENTITY['alias']
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/name
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('colab_bundle_manifest.json', json.dumps({'alias': alias, 'campaign_id': campaign_id}))
        archive.writestr('payload.bin', b'x' * 2048)
    return path


def _metadata(path, rows, pending=0, protos=None):
    connection = sqlite3.connect(path)
    connection.execute('create table items (stable_id integer, id text, trashed integer, file_size integer, '
                       'local_title text, is_tombstone integer)')
    connection.execute('create table operations (id integer, proto blob)')
    connection.executemany('insert into items values (?, ?, ?, ?, ?, ?)', rows)
    protos = list(protos or []) or [b'op']*pending
    connection.executemany('insert into operations values (?, ?)', list(enumerate(protos)))
    connection.commit()
    connection.close()
    return path


def test_campaign_bundle_is_the_single_zip_whose_manifest_names_the_campaign(tmp_path):
    with pytest.raises(FileNotFoundError):
        pub.campaign_bundle(tmp_path, IDENTITY)
    zip_path = _bundle(tmp_path, 'iquitos_test_abc_colab_modular_overlay.zip')
    assert pub.campaign_bundle(tmp_path, IDENTITY) == zip_path
    zip_path.unlink()
    _bundle(tmp_path, 'iquitos_test_abc_colab_modular_overlay.zip', campaign_id='fresh_other')
    with pytest.raises(ValueError, match='fresh_other'):
        pub.campaign_bundle(tmp_path, IDENTITY)


def test_publish_copies_verified_reuses_identical_and_never_overwrites(tmp_path):
    bundle = _bundle(tmp_path, 'iquitos_test_abc_colab_modular_overlay.zip')
    drive = tmp_path/'Mi unidad'
    drive.mkdir()
    first = pub.publish(bundle, drive)
    target = drive/'MADRL_campaigns'/bundle.name
    assert first['copied'] and target.read_bytes() == bundle.read_bytes()
    assert not list((drive/'MADRL_campaigns').glob('*.partial'))
    assert pub.publish(bundle, drive)['copied'] is False
    target.write_bytes(b'other')
    with pytest.raises(FileExistsError):
        pub.publish(bundle, drive)


def test_find_drive_root_needs_exactly_one_mount(tmp_path):
    (tmp_path/'Mi unidad').mkdir()
    assert pub.find_drive_root([tmp_path/'Mi unidad', tmp_path/'My Drive']) == tmp_path/'Mi unidad'
    with pytest.raises(FileNotFoundError):
        pub.find_drive_root([tmp_path/'none'])


def test_cloud_state_requires_a_cloud_id_with_the_size_and_no_pending_operation(tmp_path):
    name = 'iquitos_test_abc_colab_modular_overlay.zip'
    uploaded = _metadata(tmp_path/'a.db', [(1, '1cloudid', 0, 2048, name, 0), (2, '1old', 1, 2048, name, 0)])
    assert pub.cloud_state(uploaded, name, 2048) == {'cloud_ids': ['1cloudid'], 'pending_operations': 0,
                                                     'other_pending_operations': 0, 'uploaded': True}
    assert pub.cloud_state(uploaded, name, 999)['uploaded'] is False          # another size
    # an operation that names the ZIP keeps it pending
    pending = _metadata(tmp_path/'b.db', [(1, '1cloudid', 0, 2048, name, 0)],
                        protos=[b'\x08\x01"\x1a' + name.encode() + b'.part'])
    assert pub.cloud_state(pending, name, 2048)['uploaded'] is False
    # owner's sync check 2026-12-08: another file stuck in the queue does not block the ZIP
    other = _metadata(tmp_path/'d.db', [(1, '1cloudid', 0, 2048, name, 0)],
                      protos=[b'\x08\x02"\x16Propuesta completa.rar', b'\x08\x03Propuesta completa.rar.part'])
    state = pub.cloud_state(other, name, 2048)
    assert state['uploaded'] is True and state['other_pending_operations'] == 2 and state['pending_operations'] == 0
    absent = _metadata(tmp_path/'c.db', [])
    assert pub.wait_uploaded(name, 2048, databases=[absent], wait_seconds=0)['uploaded'] is False
    assert pub.wait_uploaded(name, 2048, databases=[], wait_seconds=0)['reason'] == 'drive_for_desktop_metadata_not_found'


def test_the_builder_default_is_the_zip_that_publish_finds(tmp_path):
    # Review 2026-11-29: the builder wrote outputs/colab_delivery/colab_modular_overlay.zip by default,
    # a path campaign_bundle never looks at; the default is now the campaign folder and name.
    from tools.colab import build_colab_bundle as builder
    path = builder.default_bundle_path('iquitos_test', '1234abcd' + '0' * 32, delivery=tmp_path/'outputs/colab_delivery')
    assert path == tmp_path/'outputs/colab_delivery/iquitos_test/iquitos_test_1234abcd_colab_modular_overlay.zip'
    path.parent.mkdir(parents=True)
    with zipfile.ZipFile(path, 'w') as bundle:
        bundle.writestr('colab_bundle_manifest.json', json.dumps({'alias': 'iquitos_test', 'campaign_id': 'fresh_test'}))
    assert pub.campaign_bundle(tmp_path, {'alias': 'iquitos_test', 'campaign_id': 'fresh_test'}) == path
