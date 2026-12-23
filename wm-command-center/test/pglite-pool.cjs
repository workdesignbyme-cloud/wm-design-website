// Tests only: run the actual PostgreSQL implementation against PGlite's
// embedded PostgreSQL engine, exercising real SQL without any cloud account.
const {PGlite}=require('@electric-sql/pglite');
const pg=require('pg');
class PGlitePool{
  constructor(){this.engine=new PGlite(process.env.TEST_PGLITE_DIR||'memory://')}
  query(sql,params){return this.engine.query(sql,params||[])}
  async connect(){const self=this;return {query:(sql,params)=>self.query(sql,params),release(){}}}
}
pg.Pool=PGlitePool;
