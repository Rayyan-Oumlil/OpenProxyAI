// domutils 4.1.0 fixes the open advisories but dropped these re-exports, which css-select 4/5
// and cheerio-select (no release on domutils 4 yet) still call. Remove this once they move.
export * from 'domutils4';
export {hasChildren, isCDATA, isComment, isDocument, isTag, isText} from 'domhandler';
