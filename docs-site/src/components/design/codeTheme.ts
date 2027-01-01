import type {PrismTheme} from 'prism-react-renderer';

/** The design's code colours. The card itself is coloured by design.css. */
export const codeTheme: PrismTheme = {
  plain: {color: '#f4f3ef', backgroundColor: 'transparent'},
  styles: [
    {types: ['comment'], style: {color: '#a29f95'}},
    {types: ['string', 'char', 'attr-value', 'template-string'], style: {color: '#8fd6b1'}},
    {types: ['keyword', 'boolean', 'builtin'], style: {color: '#8fc6dd'}},
    {types: ['number'], style: {color: '#e9c178'}},
    {types: ['function', 'class-name'], style: {color: '#ffffff'}},
    {types: ['property', 'attr-name', 'variable', 'key'], style: {color: '#c9dbe5'}},
  ],
};
