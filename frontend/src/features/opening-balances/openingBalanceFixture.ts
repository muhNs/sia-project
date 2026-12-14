import type { OpeningBalanceFormRow } from './types/openingBalance.types';
export function exampleOpeningRows(): OpeningBalanceFormRow[] {
  return [
    { id:'demo-1', code:'1101', name:'Kas', group:'ASSET', normalBalance:'DEBIT', status:'ACTIVE', debit:'12000000', credit:'' },
    { id:'demo-2', code:'1102', name:'Bank BCA', group:'ASSET', normalBalance:'DEBIT', status:'ACTIVE', debit:'18000000', credit:'' },
    { id:'demo-3', code:'1201', name:'Piutang Usaha', group:'ASSET', normalBalance:'DEBIT', status:'ACTIVE', debit:'6000000', credit:'' },
    { id:'demo-4', code:'2101', name:'Utang Usaha', group:'LIABILITY', normalBalance:'CREDIT', status:'ACTIVE', debit:'', credit:'4000000' },
    { id:'demo-5', code:'2102', name:'Utang Bank', group:'LIABILITY', normalBalance:'CREDIT', status:'ACTIVE', debit:'', credit:'2000000' },
    { id:'demo-6', code:'3101', name:'Modal Pemilik', group:'EQUITY', normalBalance:'CREDIT', status:'ACTIVE', debit:'', credit:'30000000' },
  ];
}
export function summarizeOpening(rows: OpeningBalanceFormRow[]) {
  const debitMinor = rows.reduce((sum,row)=>sum+Math.round(Number(row.debit || 0)*100),0);
  const creditMinor = rows.reduce((sum,row)=>sum+Math.round(Number(row.credit || 0)*100),0);
  return { totalDebit:debitMinor/100, totalCredit:creditMinor/100, difference:(debitMinor-creditMinor)/100, isBalanced:debitMinor>0 && debitMinor===creditMinor };
}
export function validOpeningAmount(value: string) {
  return value==='' || (/^\d{1,12}(\.\d{0,2})?$/.test(value) && Number.isFinite(Number(value)));
}
