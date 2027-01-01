const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {reviews, asInputs} = require('../tools/tome_feishu.cjs');

test('a recycled M slot is independent of the FS source and bound to a single revision', () => {
  const cell = stringValue => ({userEnteredValue:{stringValue}});
  const sheet = (sheetId,title,description) => ({
    properties:{sheetId,title},
    protectedRanges:[{description,range:{sheetId},editors:{users:['fixture']}}]
  });
  const review = sheet(722406344,'Mirror review','pyTome / Feishu owner review');
  const submissions = sheet(722406340,'Submission','PyTome pilot · Submission');
  const data = {base:0,source:'FS-081',date:'2027-01-01',name:'手填',urls:[],
    tiers:[3,...Array(40).fill(0)],items:[1,...Array(62).fill(0)],actions:['H','W','A','N']};
  const values = ['M-001','Accepted','',data.name,'Water','Healing III','','','','','',data.date,'',
    '0102030405060708090a0b0c',JSON.stringify(data)];
  const read = () => {
    const digest = createHash('sha256').update(JSON.stringify([
      values[0],...values.slice(3,12),values[13],values[14]])).digest('hex');
    review.data = [{startRow:3,rowData:[{values:[cell('Ticket'),...Array(14),cell('Digest')]},
      {values:[...values,digest].map(cell)}]}];
    return reviews([review,submissions]);
  };
  const [first] = read();
  assert.equal(first.ticket,'M-001');
  assert.equal(first.data.source,'FS-081');
  assert.equal(asInputs([first],Array.from({length:41},(_,i)=>i))[0].row[0].formattedValue,'M-001');
  values[13] = '0102030405060708090a0b0d';
  assert.notEqual(read()[0].revision,first.revision);
  values[0]='M-002';
  assert.throws(read);
});
