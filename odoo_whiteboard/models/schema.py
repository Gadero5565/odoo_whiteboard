"""Whiteboard schema invariants; no commits and no Odoo registry dependency."""
import logging

_logger = logging.getLogger(__name__)
INDEX = 'whiteboard_board_unique_active_name'
DEFINITION = '(user_id, company_id, name_key COLLATE "C") NULLS NOT DISTINCT WHERE active IS TRUE'


def canonical_name(name):
    return ' '.join(name.split()).lower()


def verify_name_schema(cr):
    cr.execute("SELECT current_setting('server_version_num')::int")
    if cr.fetchone()[0] < 150000:
        raise RuntimeError('Whiteboard requires PostgreSQL 15+ for NULL-equal uniqueness.')
    cr.execute("""
        SELECT i.indisunique, i.indisvalid, i.indisready, i.indislive,
               i.indnullsnotdistinct, i.indnatts, i.indnkeyatts,
               i.indexprs IS NULL, am.amname, i.indkey::text,
               i.indcollation::text, i.indoption::text,
               pg_get_expr(i.indpred, i.indrelid),
               pg_get_indexdef(i.indexrelid),
               ARRAY(SELECT opc.opcdefault FROM unnest(i.indclass::oid[]) WITH ORDINALITY AS u(opoid,n)
                     JOIN pg_opclass opc ON opc.oid=u.opoid ORDER BY u.n)
          FROM pg_index i JOIN pg_class idx ON idx.oid=i.indexrelid
          JOIN pg_am am ON am.oid=idx.relam
         WHERE i.indrelid='whiteboard_board'::regclass AND idx.relname=%s
    """, [INDEX])
    row = cr.fetchone()
    cr.execute("""SELECT attname, attnum, attnotnull FROM pg_attribute
        WHERE attrelid='whiteboard_board'::regclass
        AND attname IN ('user_id','company_id','name_key') AND NOT attisdropped""")
    attrs = {name: (num, required) for name, num, required in cr.fetchall()}
    cr.execute("SELECT 'pg_catalog.\"C\"'::regcollation::oid")
    coll = cr.fetchone()[0]
    expected_keys = ' '.join(str(attrs[k][0]) for k in ('user_id','company_id','name_key')) if len(attrs)==3 else ''
    if not (row and len(attrs)==3 and attrs['name_key'][1]
            and all(row[:5]) and row[5:9]==(3,3,True,'btree')
            and row[9]==expected_keys and row[10]==f'0 0 {coll}'
            and row[11]=='0 0 0' and (row[12] or '').strip('()')=='active IS TRUE'
            and row[14]==[True, True, True]
            and 'name_key COLLATE "C"' in row[13]
            and 'NULLS NOT DISTINCT' in row[13]):
        raise RuntimeError('Whiteboard required active-name index/column is absent or invalid; abort update.')


def migrate_names(cr):
    cr.execute('LOCK TABLE whiteboard_board IN ACCESS EXCLUSIVE MODE')
    cr.execute('ALTER TABLE whiteboard_board ADD COLUMN IF NOT EXISTS name_key varchar')
    last = 0
    while True:
        cr.execute('SELECT id,name FROM whiteboard_board WHERE id>%s ORDER BY id LIMIT 1000', [last])
        rows = cr.fetchall()
        if not rows:
            break
        keys = []
        for bid, name in rows:
            if not isinstance(name, str) or not canonical_name(name):
                raise RuntimeError(f'Whiteboard board {bid}: invalid legacy name; explicit remediation required.')
            keys.append((canonical_name(name), bid))
        cr.executemany('UPDATE whiteboard_board SET name_key=%s WHERE id=%s', keys)
        last = rows[-1][0]
    cr.execute('''SELECT user_id,company_id,array_agg(id ORDER BY id) FROM whiteboard_board
        WHERE active IS TRUE GROUP BY user_id,company_id,name_key COLLATE "C"
        HAVING count(*)>1 ORDER BY min(id) LIMIT 50''')
    conflicts = cr.fetchall()
    if conflicts:
        raise RuntimeError(f'Whiteboard conflicting active board IDs (owner,company,IDs; up to 50 groups): {conflicts!r}. No automatic renaming or deletion.')
    cr.execute('ALTER TABLE whiteboard_board ALTER COLUMN name_key SET NOT NULL')
    cr.execute('DROP INDEX IF EXISTS whiteboard_board_unique_active_name')
    cr.execute('CREATE UNIQUE INDEX whiteboard_board_unique_active_name ON whiteboard_board '+DEFINITION)
    cr.execute('COMMENT ON INDEX whiteboard_board_unique_active_name IS %s', ['UNIQUE INDEX '+DEFINITION])
    verify_name_schema(cr)


def remediate_managed_attachments(cr):
    cr.execute('LOCK TABLE ir_attachment IN SHARE ROW EXCLUSIVE MODE')
    cr.execute("""SELECT a.id FROM ir_attachment a LEFT JOIN whiteboard_board b ON b.id=a.res_id
       WHERE a.res_model='whiteboard.board' AND a.res_field='thumbnail'
       AND (b.id IS NULL OR a.type IS DISTINCT FROM 'binary' OR coalesce(a.url,'')<>'')
       ORDER BY a.id LIMIT 100""")
    invalid = cr.fetchall()
    cr.execute("""SELECT res_id,array_agg(id ORDER BY id) FROM ir_attachment
       WHERE res_model='whiteboard.board' AND res_field='thumbnail'
       GROUP BY res_id HAVING count(*)>1 LIMIT 100""")
    duplicates = cr.fetchall()
    if invalid or duplicates:
        raise RuntimeError(f'Whiteboard ambiguous thumbnail associations: invalid={invalid!r}, duplicates={duplicates!r}. Explicit remediation required.')
    cr.execute("""UPDATE ir_attachment SET public=false,access_token=NULL
       WHERE res_model='whiteboard.board' AND res_field='thumbnail'
       AND (public IS TRUE OR coalesce(access_token,'')<>'') RETURNING id""")
    ids = [row[0] for row in cr.fetchall()]
    _logger.info('Whiteboard revoked public/token exposure for managed attachment IDs: %s', ids)


def verify_unique(cr, table, columns):
    cr.execute("""SELECT ARRAY(SELECT a.attname::text FROM unnest(c.conkey) WITH ORDINALITY AS u(attnum,n)
                       JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=u.attnum ORDER BY u.n)
          FROM pg_constraint c JOIN pg_index i ON i.indexrelid=c.conindid
         WHERE c.conrelid=%s::regclass AND c.contype='u' AND c.convalidated
           AND NOT c.condeferrable AND i.indisunique AND i.indisvalid AND i.indisready AND i.indislive""", [table])
    if list(columns) not in [row[0] for row in cr.fetchall()]:
        raise RuntimeError(f'Whiteboard required private uniqueness constraint missing: {table} {columns!r}')
